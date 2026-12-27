"""Order endpoints. Handlers translate HTTP to repo calls and never touch SQL."""
from app.errors import ApiError
from app.money import to_cents
from app.repo import OrderRepo


def get_order(repo: OrderRepo, order_id: str) -> dict:
    order = repo.get(order_id)
    return {
        "id": order["id"],
        "total_cents": order["total_cents"],
        "refunded_cents": order["refunded_cents"],
        "status": order["status"],
    }


def refund_order(repo: OrderRepo, order_id: str, amount, idempotency_key: str) -> dict:
    if not idempotency_key:
        raise ApiError("idempotency_key_required", "Idempotency-Key header is required")
    existing = repo.refund_by_key(idempotency_key)
    if existing is not None:
        return existing
    order = repo.get(order_id)
    cents = to_cents(amount)
    remaining = order["total_cents"] - order["refunded_cents"]
    if cents > remaining:
        raise ApiError("refund_too_large", f"only {remaining} cents remain refundable")
    return repo.add_refund(order_id, cents, idempotency_key)
