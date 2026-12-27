"""Behaviour the team already agreed on, written down as tests."""
import sqlite3

import pytest

from app.errors import ApiError
from app.handlers.orders import refund_order
from app.repo import OrderRepo


@pytest.fixture
def repo():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE orders (id TEXT, total_cents INT, refunded_cents INT, status TEXT)")
    conn.execute("CREATE TABLE refunds (order_id TEXT, amount_cents INT, idempotency_key TEXT)")
    conn.execute("INSERT INTO orders VALUES ('o1', 5000, 0, 'paid')")
    return OrderRepo(conn)


def test_partial_refund_keeps_integer_cents(repo):
    out = refund_order(repo, "o1", 1250, "key-1")
    assert out["refunded_cents"] == 1250


def test_third_refund_of_a_1000_cent_order_splits_exactly(repo):
    conn = repo.conn
    conn.execute("UPDATE orders SET total_cents = 1000 WHERE id = 'o1'")
    refund_order(repo, "o1", 333, "k1")
    refund_order(repo, "o1", 333, "k2")
    refund_order(repo, "o1", 334, "k3")
    order = repo.get("o1")
    assert order["refunded_cents"] == 1000


def test_repeat_with_same_idempotency_key_does_not_double_refund(repo):
    first = refund_order(repo, "o1", 500, "same")
    again = refund_order(repo, "o1", 500, "same")
    assert first == again
    assert repo.get("o1")["refunded_cents"] == 500


def test_refund_above_remaining_is_refused(repo):
    with pytest.raises(ApiError) as err:
        refund_order(repo, "o1", 6000, "k9")
    assert err.value.code == "refund_too_large"
