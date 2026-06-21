import logging
import time

from nameko.events import EventDispatcher, event_handler
from nameko.rpc import rpc
from db import get_connection, init_db, update_order_status, get_order_created_at, update_order_status_if_pending

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("order_service")

def _ts():
    return time.time()

def _log(event: str, order_id: str, **fields):
    """Best-effort structured-ish logging for flowchart timing."""
    base = f"[saga][{order_id}] t={_ts():.3f}s {event}"
    if fields:
        extras = " ".join([f"{k}={v}" for k, v in fields.items()])
        logger.info("%s %s", base, extras)
    else:
        logger.info("%s", base)

ORDER_CONFIRMED = "CONFIRMED"
ORDER_CANCELLED = "CANCELLED"

ORDER_CREATED = "order_created"
STOCK_RESERVATION_FAILED = "stock_reservation_failed"
PAYMENT_AUTHORIZED = "payment_authorized"
PAYMENT_FAILED = "payment_failed"

state = {}

class OrderService:
    name = "order_service"
    dispatch = EventDispatcher()

    def __init__(self):
        init_db()

    @rpc
    def create_order_saga(self, order_id, customer_name, product_id, qty, amount, fail_mode=None):
        now = _ts()
        _log("STEP create_order_saga START", order_id, customer_name=customer_name, product_id=product_id, qty=qty, amount=amount, fail_mode=fail_mode)
        existing = self.get_order(order_id)

        if existing:
            logger.info("[saga][%s] t=%s create_order_saga ALREADY_EXISTS", order_id, now)
            return {"success": True, "order": existing}

        conn = get_connection()

        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO orders (order_id, customer_name, total_amount, status)
            VALUES (?, ?, ?, ?)
            """,
            (order_id, customer_name, amount, "PENDING"),
        )
        conn.commit()
        conn.close()

        self.dispatch(
            ORDER_CREATED,
            {
                "order_id": order_id,
                "customer_name": customer_name,
                "product_id": product_id,
                "qty": qty,
                "amount": amount,
                "fail_mode": fail_mode,
            },
        )
        logger.info("[saga][%s] t=%s create_order_saga START", order_id, now)

        return {
            "success": True,
            "order": {
                "order_id": order_id,
                "customer_name": customer_name,
                "total_amount": amount,
                "status": "PENDING",
            },
        }

    @rpc
    def get_order(self, order_id):
        _log("STEP get_order", order_id)

        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        row = cur.fetchone()
        conn.close()

        if not row:
            return None

        return {
            "order_id": row["order_id"],
            "customer_name": row["customer_name"],
            "total_amount": row["total_amount"],
            "status": row["status"],
            "created_at": row["created_at"],
        }

    @rpc
    def get_order_result(self, order_id):
        """Return final saga outcome for a given order.

        Returns:
            {"ready": bool, "success": bool, "order": {...}|None}
        """
        order = self.get_order(order_id)
        if not order:
            return {"ready": False, "success": False, "order": None}

        status = order.get("status")
        if status == ORDER_CONFIRMED:
            return {"ready": True, "success": True, "order": order}
        if status == ORDER_CANCELLED:
            return {"ready": True, "success": False, "order": order}

        created_at = order.get("created_at")
        ttl_seconds = float(30)
        if created_at is not None:
            try:
                from datetime import datetime
                created_dt = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
                age = (time.time() - created_dt.timestamp())
                if age >= ttl_seconds:
                    updated = update_order_status_if_pending(order_id, "CANCELLED")
                    if updated:
                        logger.info("[saga][%s] t=%s FINAL TIMEOUT_PAYMENT order cancelled; triggering inventory compensation", order_id, _ts())
                        try:
                            from nameko.standalone.rpc import ClusterRpcProxy
                            config = {'AMQP_URI': 'amqp://admin:admin@rabbitmq-5673:5672/saga_app'}
                            with ClusterRpcProxy(config, timeout=10) as proxy:
                                proxy.inventory_service.compensate_timeout_cancel(order_id)
                        except Exception as e:
                            logger.info("[saga][%s] t=%s timeout compensation inventory failed: %s", order_id, _ts(), str(e))
                    order = self.get_order(order_id)

            except Exception:
                pass

        status = (order.get("status") or "")
        if status == ORDER_CONFIRMED:
            return {"ready": True, "success": True, "order": order}
        if status == ORDER_CANCELLED:
            return {"ready": True, "success": False, "order": order}

        return {"ready": False, "success": False, "order": order}


    @event_handler("inventory_service", STOCK_RESERVATION_FAILED)
    def handle_stock_reservation_failed(self, payload):
        order_id = payload["order_id"]
        _log("EVENT handle_stock_reservation_failed", order_id, payload=payload)
        update_order_status(order_id, "CANCELLED")


    @event_handler("payment_service", PAYMENT_AUTHORIZED)
    def handle_payment_authorized(self, payload):
        order_id = payload["order_id"]
        now = _ts()
        update_order_status(order_id, "CONFIRMED")
        logger.info("[saga][%s] t=%s FINAL SUCCESS", order_id, now)

    @event_handler("payment_service", PAYMENT_FAILED)
    def handle_payment_failed(self, payload):
        order_id = payload["order_id"]
        now = _ts()
        update_order_status(order_id, "CANCELLED")
        logger.info("[saga][%s] t=%s FINAL FAIL payment_failed", order_id, now)

