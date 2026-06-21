import sqlite3
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "payments.db")


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            payment_id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL UNIQUE,
            amount REAL NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    conn.commit()
    conn.close()


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_payment(payment_id, order_id, amount, status):
    conn = get_connection()
    cursor = conn.cursor()
    ts = now_str()

    cursor.execute(
        """
        INSERT INTO payments (
            payment_id, order_id, amount, status,
            created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (payment_id, order_id, amount, status, ts, ts),
    )

    conn.commit()
    conn.close()


def update_payment_status(payment_id, status):
    conn = get_connection()
    cursor = conn.cursor()
    ts = now_str()

    cursor.execute(
        """
        UPDATE payments
        SET status = ?, updated_at = ?
        WHERE payment_id = ?
        """,
        (status, ts, payment_id),
    )

    conn.commit()
    conn.close()


def get_payment_by_order(order_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM payments WHERE order_id = ?", (order_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None
