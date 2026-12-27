---
id: STD-003
kind: standard
severity: must
paths: app/money.py, app/handlers/*.py, app/repo.py
forbid: float(||round(||.2f||* 0.
---
Money is integer cents end to end: no floats, no `round()`, no formatting into strings on the way
in or out. Use `app.money.to_cents` to parse and `app.money.split_cents` to divide. Floats lost a
cent on a real refund (INC-2026-12-02) and cost a support escalation and a manual ledger fix.
