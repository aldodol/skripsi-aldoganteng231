import uuid
from nameko.events import EventDispatcher, event_handler
from nameko.rpc import rpc

import db
import logging
import time

ORDER_CREATED = "order_created"
STOCK_RESERVED = "stock_reserved"
STOCK_RESERVATION_FAILED = "stock_reservation_failed"
PAYMENT_AUTHORIZED = "payment_authorized"
PAYMENT_FAILED = "payment_failed"


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("inventory_service")

def _ts():
    return time.time()

def _log(event: str, order_id: str = None, **fields):
    oid = order_id if order_id is not None else "-"
    base = f"[saga][{oid}] t={_ts():.3f}s {event}"
    if fields:
        extras = " ".join([f"{k}={v}" for k, v in fields.items()])
        logger.info("%s %s", base, extras)
    else:
        logger.info("%s", base)

class InventoryService:
    name = "inventory_service"
    dispatch = EventDispatcher()

    @rpc
    def init_inventory(self, product_id, product_name, stock_qty):
        db.init_db()
        db.upsert_inventory(product_id, product_name, stock_qty)
        return {"product_id": product_id, "stock_qty": stock_qty}

    @rpc
    def get_inventory(self, product_id):
        db.init_db()
        inv = db.get_inventory(product_id)
        return inv

    @event_handler("order_service", ORDER_CREATED)
    def reserve_stock_for_order(self, payload):
        db.init_db()
        _log("RECEIVE EVENT ORDER_CREATED", payload.get("order_id"), payload=payload)


        injected_mode = payload.get("fail_mode")
        if injected_mode == "INVENTORY_FAIL":
            order_id = payload["order_id"]
            _log("STEP INVENTORY_FAIL injected", order_id, fail_mode=injected_mode)

            product_id = payload["product_id"]
            qty = payload["qty"]
            amount = payload["amount"]

            self.dispatch(
                STOCK_RESERVATION_FAILED,
                {
                    "order_id": order_id,
                    "product_id": product_id,
                    "qty": qty,
                    "amount": amount,
                    "error": "INJECTED_INVENTORY_FAIL",
                    "fail_mode": injected_mode,
                },
            )
            return

        order_id = payload["order_id"]
        product_id = payload["product_id"]
        qty = payload["qty"]
        amount = payload["amount"]

        _log("STEP decrease_stock", payload["order_id"], product_id=product_id, qty=qty)
        ok, code = db.decrease_stock(product_id, qty)
        if not ok:
            _log("STEP decrease_stock FAIL", payload["order_id"], error=code)
            self.dispatch(

                STOCK_RESERVATION_FAILED,
                {
                    "order_id": order_id,
                    "product_id": product_id,
                    "qty": qty,
                    "amount": amount,
                    "error": code,
                },
            )
            return

        reservation_id = f"RES-{uuid.uuid4()}"
        _log("STEP create_reservation", payload["order_id"], reservation_id=reservation_id)
        db.create_reservation(

            reservation_id=reservation_id,
            order_id=order_id,
            product_id=product_id,
            qty=qty,
            status="PENDING",
        )

        _log("DISPATCH EVENT STOCK_RESERVED", order_id, reservation_id=reservation_id)
        self.dispatch(
            STOCK_RESERVED,

            {
                "reservation_id": reservation_id,
                "order_id": order_id,
                "product_id": product_id,
                "qty": qty,
                "amount": amount,
                "fail_mode": injected_mode,
            },
        )

    @event_handler("payment_service", PAYMENT_AUTHORIZED)
    def confirm_reservation(self, payload):
        db.init_db()
        _log("RECEIVE EVENT PAYMENT_AUTHORIZED", payload.get("order_id"), payload=payload)
        reservation = db.get_reservation_by_order(payload["order_id"])

        if not reservation:
            _log("STEP confirm_reservation missing reservation", payload.get("order_id"))
            return

        _log("STEP update_reservation_status CONFIRMED", payload["order_id"], reservation_id=reservation["reservation_id"])
        db.update_reservation_status(reservation["reservation_id"], "CONFIRMED")


    @event_handler("payment_service", PAYMENT_FAILED)
    def cancel_reservation(self, payload):
        db.init_db()
        _log("RECEIVE EVENT PAYMENT_FAILED", payload.get("order_id"), payload=payload)
        reservation = db.get_reservation_by_order(payload["order_id"])

        if not reservation or reservation["status"] != "PENDING":
            return

        db.increase_stock(reservation["product_id"], reservation["qty"])
        db.update_reservation_status(reservation["reservation_id"], "CANCELLED")

    @rpc
    def compensate_timeout_cancel(self, order_id):
        db.init_db()
        cancelled = db.cancel_reservation_if_pending_by_order(order_id)
        return {"order_id": order_id, "compensated": cancelled}


