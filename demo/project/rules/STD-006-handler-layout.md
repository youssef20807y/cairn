---
id: STD-006
kind: standard
severity: must
paths: app/*.py, app/handlers/*.py
---
HTTP handlers live in `app/handlers/`, one endpoint per module named after it
(`app/handlers/refund_order.py`). A handler module dropped straight into `app/` breaks the import
boundaries the tests and the deploy step rely on, and it is how a change slips past the rules that
are scoped to `app/handlers/`.
