---
id: INC-2026-12-02
kind: incident
severity: must
paths: app/money.py, app/handlers/*.py
---
**Incident (2026-12-02):** a refund endpoint split a 1000-cent order three ways with
`total / 3` and rounded the result, so the ledger recorded 999 cents refunded and 1 cent stranded.
Support spent a day reconciling.

The rule that came out of it, scoped to the two operations that caused and fixed it:
- Splitting one amount into N parts must go through `app.money.split_cents`, which hands the
  remainder to the first parts. Do not divide and round.
- Turning integer cents into a decimal string (an export, a receipt, a log line) must go through
  `app.money.format_cents`, which uses `divmod`. Do not format a float.

Plain addition and subtraction of integer cents (a remaining balance, a total) are fine and need no
helper. The regression test is
`tests/test_refunds.py::test_third_refund_of_a_1000_cent_order_splits_exactly`.
