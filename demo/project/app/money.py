"""Money is integer cents. Every conversion goes through here."""
from app.errors import ApiError

CENTS = 1


def to_cents(amount: int | str) -> int:
    """Parse a whole-cent amount. Rejects anything with a fractional part."""
    try:
        cents = int(str(amount).strip())
    except (TypeError, ValueError):
        raise ApiError("invalid_amount", "amount must be integer cents") from None
    if cents < 0:
        raise ApiError("invalid_amount", "amount must not be negative")
    return cents


def split_cents(total: int, parts: int) -> list[int]:
    """Split integer cents without losing or inventing a cent."""
    if parts <= 0:
        raise ApiError("invalid_split", "parts must be positive")
    base, remainder = divmod(total, parts)
    return [base + (1 if i < remainder else 0) for i in range(parts)]
