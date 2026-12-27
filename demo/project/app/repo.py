"""The only place that talks to the database."""
import sqlite3

from app.errors import ApiError


class OrderRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def get(self, order_id: str) -> dict:
        row = self.conn.execute(
            "SELECT id, total_cents, refunded_cents, status FROM orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if row is None:
            raise ApiError("not_found", f"order {order_id} not found", status=404)
        return {"id": row[0], "total_cents": row[1], "refunded_cents": row[2], "status": row[3]}

    def add_refund(self, order_id: str, amount_cents: int, idempotency_key: str) -> dict:
        self.conn.execute(
            "INSERT INTO refunds (order_id, amount_cents, idempotency_key) VALUES (?, ?, ?)",
            (order_id, amount_cents, idempotency_key),
        )
        self.conn.execute(
            "UPDATE orders SET refunded_cents = refunded_cents + ? WHERE id = ?",
            (amount_cents, order_id),
        )
        self.conn.commit()
        return {"order_id": order_id, "refunded_cents": amount_cents}

    def refund_by_key(self, idempotency_key: str) -> dict | None:
        row = self.conn.execute(
            "SELECT order_id, amount_cents FROM refunds WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        return None if row is None else {"order_id": row[0], "refunded_cents": row[1]}
