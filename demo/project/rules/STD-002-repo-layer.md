---
id: STD-002
kind: standard
severity: must
paths: app/handlers/*.py
forbid: conn.execute(||sqlite3.||SELECT ||INSERT INTO ||UPDATE orders
---
Handlers never touch the database. All SQL lives in `app/repo.py` behind a `OrderRepo` method, so
the Postgres migration (ADR-001) and the audit-log trigger stay in one file.
