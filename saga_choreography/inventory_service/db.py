import sqlite3
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "inventory.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory (
            product_id TEXT PRIMARY KEY,
            product_name TEXT NOT NULL,
            stock_qty INTEGER NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory_reservations (
            reservation_id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            product_id TEXT NOT NULL,
            qty INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """)

    conn.commit()
    conn.close()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_inventory(product_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM inventory WHERE product_id = ?", (product_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def upsert_inventory(product_id, product_name, stock_qty):
    conn = get_connection()
    cursor = conn.cursor()
    existing = get_inventory(product_id)
    ts = now_str()

    if existing:
        cursor.execute(
            """
            UPDATE inventory
            SET product_name = ?, stock_qty = ?, updated_at = ?
            WHERE product_id = ?
            """,
            (product_name, stock_qty, ts, product_id),
        )
    else:
        cursor.execute(
            """
            INSERT INTO inventory (product_id, product_name, stock_qty, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (product_id, product_name, stock_qty, ts),
        )

    conn.commit()
    conn.close()


def create_reservation(reservation_id, order_id, product_id, qty, status):
    conn = get_connection()
    cursor = conn.cursor()
    ts = now_str()

    cursor.execute(
        """
        INSERT INTO inventory_reservations (
            reservation_id, order_id, product_id, qty,
            status, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (reservation_id, order_id, product_id, qty, status, ts, ts),
    )

    conn.commit()
    conn.close()


def update_reservation_status(reservation_id, status):
    conn = get_connection()
    cursor = conn.cursor()
    ts = now_str()

    cursor.execute(
        """
        UPDATE inventory_reservations
        SET status = ?, updated_at = ?
        WHERE reservation_id = ?
        """,
        (status, ts, reservation_id),
    )

    conn.commit()
    conn.close()


def get_reservation_by_order(order_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM inventory_reservations WHERE order_id = ?", (order_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def cancel_reservation_if_pending_by_order(order_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT reservation_id, product_id, qty, status
        FROM inventory_reservations
        WHERE order_id = ?
        """,
        (order_id,),
    )
    row = cursor.fetchone()
    if not row or row["status"] != "PENDING":
        conn.close()
        return False

    reservation_id = row["reservation_id"]
    product_id = row["product_id"]
    qty = row["qty"]

    cursor.execute("SELECT stock_qty FROM inventory WHERE product_id = ?", (product_id,))
    stock_row = cursor.fetchone()
    if not stock_row:
        conn.close()
        return False

    current_qty = stock_row["stock_qty"]
    new_qty = current_qty + qty
    ts = now_str()
    cursor.execute(
        """
        UPDATE inventory
        SET stock_qty = ?, updated_at = ?
        WHERE product_id = ?
        """,
        (new_qty, ts, product_id),
    )

    cursor.execute(
        """
        UPDATE inventory_reservations
        SET status = ?, updated_at = ?
        WHERE reservation_id = ?
        """,
        ("CANCELLED", ts, reservation_id),
    )

    conn.commit()
    conn.close()
    return True



def decrease_stock(product_id, qty):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT stock_qty FROM inventory WHERE product_id = ?", (product_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return False, "PRODUCT_NOT_FOUND"

    current_qty = row["stock_qty"]
    if current_qty < qty:
        conn.close()
        return False, "INSUFFICIENT_STOCK"

    new_qty = current_qty - qty
    ts = now_str()
    cursor.execute(
        """
        UPDATE inventory
        SET stock_qty = ?, updated_at = ?
        WHERE product_id = ?
        """,
        (new_qty, ts, product_id),
    )

    conn.commit()
    conn.close()
    return True, "OK"


def increase_stock(product_id, qty):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT stock_qty FROM inventory WHERE product_id = ?", (product_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return False, "PRODUCT_NOT_FOUND"

    current_qty = row["stock_qty"]
    new_qty = current_qty + qty
    ts = now_str()
    cursor.execute(
        """
        UPDATE inventory
        SET stock_qty = ?, updated_at = ?
        WHERE product_id = ?
        """,
        (new_qty, ts, product_id),
    )

    conn.commit()
    conn.close()
    return True, "OK"
