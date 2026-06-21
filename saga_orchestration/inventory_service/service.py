import uuid
import db
import logging
from nameko.rpc import rpc

class InventoryService:
    name = "inventory_service"

    def __init__(self):
        db.init_db()

    @rpc
    def init_inventory(self, product_id, product_name, stock_qty):
        db.upsert_inventory(product_id, product_name, stock_qty)
        return {"product_id": product_id, "stock_qty": stock_qty}

    @rpc
    def get_inventory(self, product_id):
        inv = db.get_inventory(product_id)
        return inv

    @rpc
    def reserve_stock(self, order_id, product_id, qty, fail_mode=None):
        logging.getLogger("inventory_service").info("[inventory][%s] reserve_stock product_id=%s qty=%s fail_mode=%s", order_id, product_id, qty, fail_mode)
        if fail_mode == "INVENTORY_FAIL":
            reservation_id = f"RES-{uuid.uuid4()}"
            db.create_reservation(
                reservation_id=reservation_id,
                order_id=order_id,
                product_id=product_id,
                qty=qty,
                status="FAILED",
            )
            return {
                "success": False,
                "error": "INJECTED_INVENTORY_FAIL",
                "reservation_id": reservation_id,
            }

        ok, code = db.decrease_stock(product_id, qty)
        if not ok:
            return {
                "success": False,
                "error": code,
            }

        reservation_id = f"RES-{uuid.uuid4()}"
        db.create_reservation(
            reservation_id=reservation_id,
            order_id=order_id,
            product_id=product_id,
            qty=qty,
            status="PENDING",
        )
        return {
            "success": True,
            "reservation_id": reservation_id,
            "order_id": order_id,
            "product_id": product_id,
            "qty": qty,
        }

    @rpc
    def confirm_reservation(self, order_id):
        logging.getLogger("inventory_service").info("[inventory][%s] confirm_reservation", order_id)
        res = db.get_reservation_by_order(order_id)
        if not res:
            return {"success": False, "error": "RESERVATION_NOT_FOUND"}
        db.update_reservation_status(res["reservation_id"], "CONFIRMED")
        return {"success": True}

    @rpc
    def cancel_reservation(self, order_id):
        logging.getLogger("inventory_service").info("[inventory][%s] cancel_reservation", order_id)
        res = db.get_reservation_by_order(order_id)
        if not res:
            return {"success": False, "error": "RESERVATION_NOT_FOUND"}

        # Kembalikan stok (jangan kembalikan stok jika ini adalah fail injection)
        if res["status"] != "FAILED":
            db.increase_stock(res["product_id"], res["qty"])
        db.update_reservation_status(res["reservation_id"], "CANCELLED")
        return {"success": True}


