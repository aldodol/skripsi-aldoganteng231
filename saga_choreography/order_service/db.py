import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "orders.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE NOT NULL,
            customer_name TEXT NOT NULL,
            total_amount REAL NOT NULL,
            status TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    conn.commit()
    conn.close()


def update_order_status(order_id, status):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE orders SET status = ? WHERE order_id = ?",
        (status, order_id),
    )
    conn.commit()
    conn.close()


def get_order_created_at(order_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT created_at FROM orders WHERE order_id = ?",
        (order_id,),
    )
    row = cur.fetchone()
    conn.close()
    return row["created_at"] if row else None


def update_order_status_if_pending(order_id, new_status):
    """Update order status only if it's currently PENDING.

    Returns:
        bool: True if updated, False otherwise.
    """
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE orders SET status = ? WHERE order_id = ? AND status = 'PENDING'",
        (new_status, order_id),
    )
    updated = cur.rowcount > 0
    conn.commit()
    conn.close()
    return updated

