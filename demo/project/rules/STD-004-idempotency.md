---
id: STD-004
kind: standard
severity: must
paths: app/handlers/*.py
---
Every endpoint that moves money requires an `Idempotency-Key` and returns the original result when
the same key arrives again. "Moves money" means it creates, changes or reverses a refund, a
cancellation or a payment. Check the key through `repo.refund_by_key` before writing anything, and
raise `ApiError("idempotency_key_required", ...)` when it is missing. Retries are normal: payment
providers retry on timeout. Read-only endpoints are out of scope for this rule.
