---
id: STD-001
kind: standard
severity: must
paths: app/handlers/*.py
forbid: raise ValueError(||raise Exception(||return {"error": "
---
Every handler failure leaves the API through `app.errors.ApiError`, which serialises to
`{"error": {"code": ..., "message": ...}}`. Never raise a bare `ValueError` or `Exception` from a
handler, and never build an error body by hand. Clients switch on `error.code`, so a different
shape is a breaking change for them.
