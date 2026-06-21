import uuid
import logging
import db
from nameko.rpc import rpc

class PaymentService:
    name = "payment_service"

    def __init__(self):
        db.init_db()

    @rpc
    def authorize_payment(self, order_id, amount, fail_mode=None):
        logging.getLogger("payment_service").info("[payment][%s] authorize_payment amount=%s fail_mode=%s", order_id, amount, fail_mode)
        if fail_mode == "PAYMENT_FAIL":
            payment_id = f"PAY-{uuid.uuid4()}"
            db.create_payment(
                payment_id,
                order_id,
                amount,
                "FAILED",
                failure_reason="INJECTED_PAYMENT_FAIL",
            )
            return {
                "success": False,
                "error": "INJECTED_PAYMENT_FAIL",
                "payment_id": payment_id,
            }

        existing = db.get_payment_by_order(order_id)
        if existing and existing.get("status") == "AUTHORIZED":
            return {
                "success": True,
                "payment_id": existing["payment_id"],
                "order_id": existing["order_id"],
                "amount": existing["amount"],
                "status": existing["status"],
            }

        payment_id = f"PAY-{uuid.uuid4()}"
        initial_status = "AUTHORIZED"
        db.create_payment(payment_id, order_id, amount, initial_status)
        return {
            "success": True,
            "payment_id": payment_id,
            "order_id": order_id,
            "amount": amount,
            "status": initial_status,
        }


    # Kept RPCs for observability / potential future use.
    @rpc
    def get_payment(self, order_id):
        logging.getLogger("payment_service").info("[payment][%s] get_payment", order_id)
        return db.get_payment_by_order(order_id)

    @rpc
    def refund_payment(self, order_id):
        logging.getLogger("payment_service").info("[payment][%s] refund_payment", order_id)
        payment = db.get_payment_by_order(order_id)
        if not payment:
            return {"success": False, "error": "PAYMENT_NOT_FOUND"}
        db.update_payment_status(payment["payment_id"], "REFUNDED")
        return {"success": True}

    @rpc
    def cancel_payment(self, order_id):
        logging.getLogger("payment_service").info("[payment][%s] cancel_payment", order_id)
        payment = db.get_payment_by_order(order_id)
        if not payment:
            return {"success": False, "error": "PAYMENT_NOT_FOUND"}
        db.update_payment_status(payment["payment_id"], "CANCELLED")
        return {"success": True}

