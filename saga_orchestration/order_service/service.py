from nameko.rpc import rpc
import db

class OrderService:
    name = "order_service"

    def __init__(self):
        db.init_db()

    @rpc
    def create_order(self, order_id, customer_name, total_amount):
        conn = db.get_connection()
        cur = conn.cursor()

        cur.execute(
            """
            INSERT INTO orders (order_id, customer_name, total_amount, status)
            VALUES (?, ?, ?, ?)
            """,
            (order_id, customer_name, total_amount, "PENDING"),
        )

        conn.commit()
        conn.close()

        return {"order_id": order_id, "status": "PENDING"}

    @rpc
    def get_order(self, order_id):
        conn = db.get_connection()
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
    def cancel_order(self, order_id):
        conn = db.get_connection()
        cur = conn.cursor()
        cur.execute(
            "UPDATE orders SET status = ? WHERE order_id = ?",
            ("CANCELLED", order_id),
        )
        if cur.rowcount == 0:
            conn.close()
            return {"success": False, "error": "Order not found"}
        conn.commit()
        conn.close()
        return {"success": True, "order_id": order_id, "status": "CANCELLED"}

    @rpc
    def confirm_order(self, order_id):
        conn = db.get_connection()
        cur = conn.cursor()
        cur.execute(
            "UPDATE orders SET status = ? WHERE order_id = ?",
            ("CONFIRMED", order_id),
        )
        if cur.rowcount == 0:
            conn.close()
            return {"success": False, "error": "Order not found"}
        conn.commit()
        conn.close()
        return {"success": True, "order_id": order_id, "status": "CONFIRMED"}

    @rpc
    def get_order_result(self, order_id):
        order = self.get_order(order_id)
        if not order:
            return {"ready": False, "success": False, "order": None}

        status = order.get("status")
        if status == "CONFIRMED":
            return {"ready": True, "success": True, "order": order}
        if status == "CANCELLED":
            return {"ready": True, "success": False, "order": order}

        return {"ready": False, "success": False, "order": order}

