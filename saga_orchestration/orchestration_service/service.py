import logging
import eventlet
import time
from nameko.events import EventDispatcher
from nameko.rpc import rpc, RpcProxy

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("orchestration_service")

def _ts():
    return time.time()


def _log(event: str, order_id: str, t0: float | None = None, **fields):
    t_now = _ts()
    base = f"[saga][{order_id}] t={t_now:.3f}s event={event}"
    if t0 is not None:
        base += f" dt={(t_now - t0):.3f}s"
    if fields:
        extras = " ".join([f"{k}={v}" for k, v in fields.items()])
        logger.info("%s %s", base, extras)
    else:
        logger.info("%s", base)


ORDER_CREATED = "order_created"
STOCK_RESERVED = "stock_reserved"
STOCK_RESERVATION_FAILED = "stock_reservation_failed"
PAYMENT_AUTHORIZED = "payment_authorized"
PAYMENT_FAILED = "payment_failed"

class OrchestrationService:
    name = "orchestration_service"
    dispatch = EventDispatcher()

    def __init__(self):
        self._saga_state = {}


    order_service = RpcProxy("order_service")
    inventory_service = RpcProxy("inventory_service")
    payment_service = RpcProxy("payment_service")

    TTL_SECONDS = 30

    @rpc
    def create_order_saga(self, order_id, customer_name, product_id, qty, amount, fail_mode=None):
        if order_id not in self._saga_state:
            self._saga_state[order_id] = {
                "order": None,
                "inventory_reservation": None,
                "payment": None,
                "fail_mode": fail_mode,
                "done": eventlet.event.Event(),
                "errors": [],
                "t0": _ts(),
            }

        logger.info(
            "[saga][%s] t=%s create_order_saga BLOCKING_START",
            order_id,
            self._saga_state[order_id]["t0"],
        )

        t0 = _ts()
        _log("STEP orchestrate START", order_id, t0, customer_name=customer_name, product_id=product_id, qty=qty, amount=amount, fail_mode=fail_mode)

        def ttl_reached() -> bool:
            return (time.time() - t0) >= self.TTL_SECONDS

        def compensate_timeout(step: str, reason: str):
            _log("TIMEOUT trigger compensate", order_id, t0, step=step, reason=reason)
            try:
                self.inventory_service.cancel_reservation(order_id)
            except Exception as e:
                _log("TIMEOUT inventory.cancel_reservation ERROR", order_id, t0, error=str(e))
            try:
                self.order_service.cancel_order(order_id)
            except Exception as e:
                _log("TIMEOUT order.cancel_order ERROR", order_id, t0, error=str(e))
            return {
                "success": False,
                "step": "TIMEOUT",
                "errors": [f"TIMEOUT_AT_STEP={step}", f"reason={reason}"],
            }

        # 1) create order
        if ttl_reached():
            return compensate_timeout("ORDER_CREATE", "TTL_EXCEEDED_BEFORE_ORDER_CREATE")

        _log("STEP order_service.create_order START", order_id, t0)

        order = self.order_service.create_order(order_id, customer_name, amount)
        _log("STEP order_service.create_order RPC_RETURN", order_id, t0, rpc_result=order)
        self._saga_state[order_id]["order"] = order

        # 2) inventory reserve
        _log("STEP inventory_service.reserve_stock START", order_id, t0)
        try:
            reserve_result = self.inventory_service.reserve_stock(
                order_id,
                product_id,
                qty,
                fail_mode=fail_mode,
            )
        except Exception as exc:
            _log("STEP inventory_service.reserve_stock RPC_ERROR", order_id, t0, error=str(exc))
            return {"success": False, "step": "INVENTORY", "errors": [f"INVENTORY_RPC_ERROR: {exc}"]}
        _log("STEP inventory_service.reserve_stock RPC_RETURN", order_id, t0, rpc_result=reserve_result)

        if not reserve_result.get("success"):
            _log("BRANCH INVENTORY_FAIL business", order_id, t0, error=reserve_result.get("error"))
            try:
                cancel_res = self.order_service.cancel_order(order_id)
                _log("STEP order_service.cancel_order RPC_RETURN (inventory fail)", order_id, t0, rpc_result=cancel_res)
            except Exception as cancel_exc:
                _log("STEP order_service.cancel_order RPC_ERROR (inventory fail)", order_id, t0, error=str(cancel_exc))
                return {
                    "success": False,
                    "step": "INVENTORY",
                    "errors": [
                        f"INVENTORY_BUSINESS_ERROR: {reserve_result.get('error')}",
                        f"CANCEL_ORDER_RPC_ERROR: {cancel_exc}",
                    ],
                }
            return {"success": False, "step": "INVENTORY", "errors": [f"INVENTORY_BUSINESS_ERROR: {reserve_result.get('error')}"]}

        self._saga_state[order_id]["inventory_reservation"] = reserve_result

        # 3) payment authorize
        _log("STEP payment_service.authorize_payment START", order_id, t0)
        try:
            payment_result = self.payment_service.authorize_payment(
                order_id,
                amount,
                fail_mode=fail_mode,
            )
            _log("STEP payment_service.authorize_payment RPC_RETURN", order_id, t0, rpc_result=payment_result)
        except Exception as exc:
            try:
                self.inventory_service.cancel_reservation(order_id)
            except Exception as cancel_inv_exc:
                return {
                    "success": False,
                    "step": "PAYMENT",
                    "errors": [f"PAYMENT_RPC_ERROR: {exc}", f"CANCEL_INVENTORY_RPC_ERROR: {cancel_inv_exc}"],
                }
            try:
                self.order_service.cancel_order(order_id)
            except Exception as cancel_order_exc:
                return {
                    "success": False,
                    "step": "PAYMENT",
                    "errors": [f"PAYMENT_RPC_ERROR: {exc}", f"CANCEL_ORDER_RPC_ERROR: {cancel_order_exc}"],
                }
            return {"success": False, "step": "PAYMENT", "errors": [f"PAYMENT_RPC_ERROR: {exc}"]}

        if not payment_result.get("success"):
            _log("BRANCH PAYMENT_FAIL business", order_id, t0, error=payment_result.get("error") or payment_result.get("status"))
            try:
                self.inventory_service.cancel_reservation(order_id)
            except Exception as cancel_exc:
                return {
                    "success": False,
                    "step": "PAYMENT",
                    "errors": [
                        f"PAYMENT_BUSINESS_ERROR: {payment_result.get('error') or payment_result.get('status')}",
                        f"CANCEL_INVENTORY_RPC_ERROR: {cancel_exc}",
                    ],
                }
            try:
                self.order_service.cancel_order(order_id)
            except Exception as cancel_order_exc:
                return {
                    "success": False,
                    "step": "PAYMENT",
                    "errors": [
                        f"PAYMENT_BUSINESS_ERROR: {payment_result.get('error') or payment_result.get('status')}",
                        f"CANCEL_ORDER_RPC_ERROR: {cancel_order_exc}",
                    ],
                }
            return {
                "success": False,
                "step": "PAYMENT",
                "errors": [f"PAYMENT_BUSINESS_ERROR: {payment_result.get('error') or payment_result.get('status') or 'PAYMENT_FAILED'}"],
            }

        # 4) finalize (confirm)
        try:
            self.inventory_service.confirm_reservation(order_id)
        except Exception as exc:
            return {"success": False, "step": "INVENTORY_CONFIRM", "errors": [f"INVENTORY_CONFIRM_ERROR: {exc}"]}

        try:
            self.order_service.confirm_order(order_id)
        except Exception as exc:
            return {"success": False, "step": "ORDER_CONFIRM", "errors": [f"ORDER_CONFIRM_ERROR: {exc}"]}

        return {
            "success": True,
            "order": self._saga_state[order_id]["order"],
            "inventory_reservation": reserve_result,
            "payment": payment_result,
            "errors": [],
        }

    def _finalize_success(self, order_id):
        state = self._saga_state.get(order_id)
        if not state:
            return
        now = _ts()
        state["success"] = True
        state["step"] = "DONE"
        state["t_end"] = now
        logger.info(
            "[saga][%s] t=%s FINAL SUCCESS total=%ss",
            order_id,
            now,
            round(now - state.get("t0", now), 6),
        )
        state["done"].send(True)


    def _finalize_failed(self, order_id, step):
        state = self._saga_state.get(order_id)
        if not state:
            return
        now = _ts()
        state["success"] = False
        state["step"] = step
        state["t_end"] = now
        logger.info(
            "[saga][%s] t=%s FINAL FAIL step=%s total=%ss",
            order_id,
            now,
            step,
            round(now - state.get("t0", now), 6),
        )
        if not state["done"].ready():
            state["done"].send(True)



