import sqlite3
from pathlib import Path
from datetime import datetime, timedelta

DB_PATH = Path(__file__).parent / "inventory.db"

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory (
            product_id TEXT PRIMARY KEY,
            product_name TEXT NOT NULL,
            stock_qty INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory_reservations (
            reservation_id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            product_id TEXT NOT NULL,
            qty INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )

        """
    )
    conn.commit()
    conn.close()

def cleanup_old_records():
    conn = get_connection()
    cur = conn.cursor()
    cutoff = datetime.now() - timedelta(hours=1)
    cur.execute(
        "DELETE FROM inventory_reservations WHERE created_at < ?",
        (cutoff,)
    )
    conn.commit()
    conn.close()

def upsert_inventory(product_id, product_name, stock_qty):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT OR REPLACE INTO inventory (product_id, product_name, stock_qty)
        VALUES (?, ?, ?)
        """,
        (product_id, product_name, stock_qty)
    )
    conn.commit()
    conn.close()

def get_inventory(product_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM inventory WHERE product_id = ?", (product_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def decrease_stock(product_id, qty):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT stock_qty FROM inventory WHERE product_id = ?", (product_id,))
    row = cur.fetchone()
    if not row or row['stock_qty'] < qty:
        conn.close()
        return False, "INSUFFICIENT_STOCK"
    cur.execute(
        "UPDATE inventory SET stock_qty = stock_qty - ? WHERE product_id = ?",
        (qty, product_id)
    )
    conn.commit()
    conn.close()
    return True, None

def increase_stock(product_id, qty):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "UPDATE inventory SET stock_qty = stock_qty + ? WHERE product_id = ?",
        (qty, product_id)
    )
    conn.commit()
    conn.close()

def get_reservation_by_order(order_id):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM inventory_reservations WHERE order_id = ?", (order_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None

def create_reservation(reservation_id, order_id, product_id, qty, status):
    conn = get_connection()
    ts = datetime.now()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO inventory_reservations (
            reservation_id, order_id, product_id, qty, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (reservation_id, order_id, product_id, qty, status, ts, ts)
    )
    conn.commit()
    conn.close()

def update_reservation_status(reservation_id, status):
    conn = get_connection()
    ts = datetime.now()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE inventory_reservations 
        SET status = ?, updated_at = ?
        WHERE reservation_id = ?
        """,
        (status, ts, reservation_id)
    )
    conn.commit()
    conn.close()

