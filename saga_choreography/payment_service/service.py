import uuid
import time
import logging

from nameko.events import EventDispatcher, event_handler
from nameko.rpc import rpc

import db
import os
import random

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("payment_service")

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

STOCK_RESERVED = "stock_reserved"
PAYMENT_AUTHORIZED = "payment_authorized"
PAYMENT_FAILED = "payment_failed"


class PaymentService:
    name = "payment_service"
    dispatch = EventDispatcher()

    @rpc
    def get_payment(self, order_id):
        db.init_db()
        payment = db.get_payment_by_order(order_id)
        return payment

    @event_handler("inventory_service", STOCK_RESERVED)
    def authorize_payment(self, payload):
        db.init_db()
        _log("RECEIVE EVENT STOCK_RESERVED", payload.get("order_id"), payload=payload)

        injected_mode = payload.get("fail_mode")
        if injected_mode == "PAYMENT_FAIL":
            order_id = payload["order_id"]
            _log("STEP PAYMENT_FAIL injected", order_id, fail_mode=injected_mode)

            amount = payload.get("amount")

            # Persist a FAILED payment record (so failure is observable in DB)
            payment_id = f"PAY-{uuid.uuid4()}"
            status = "FAILED"
            _log("STEP create_payment FAILED", order_id, payment_id=payment_id, amount=amount, status=status)
            db.create_payment(payment_id, order_id, amount, status)


            _log("DISPATCH EVENT PAYMENT_FAILED", order_id, payment_id=payment_id)
            self.dispatch(
                PAYMENT_FAILED,


                {
                    "order_id": order_id,
                    "payment_id": payment_id,
                    "status": status,
                },
            )
            return

        order_id = payload["order_id"]
        amount = payload["amount"]

        existing = db.get_payment_by_order(order_id)
        if existing:
            _log(
                "STEP existing payment found",
                order_id,
                payment_id=existing.get("payment_id"),
                status=existing.get("status"),
            )
            _log("DISPATCH EVENT PAYMENT_AUTHORIZED (existing)", order_id, payment_id=existing.get("payment_id"))
            self.dispatch(
                PAYMENT_AUTHORIZED,
                {
                    "payment_id": existing["payment_id"],
                    "order_id": existing["order_id"],
                    "amount": existing["amount"],
                    "status": existing["status"],
                },
            )
            return

        payment_id = f"PAY-{uuid.uuid4()}"
        initial_status = "AUTHORIZED"

        _log("STEP create_payment AUTHORIZED", order_id, payment_id=payment_id, amount=amount, status=initial_status)
        db.create_payment(payment_id, order_id, amount, initial_status)

        _log("DISPATCH EVENT PAYMENT_AUTHORIZED", order_id, payment_id=payment_id, status=initial_status)
        self.dispatch(
            PAYMENT_AUTHORIZED,
            {
                "payment_id": payment_id,
                "order_id": order_id,
                "amount": amount,
                "status": initial_status,
            },
        )
