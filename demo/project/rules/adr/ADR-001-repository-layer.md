---
id: ADR-001
kind: adr
severity: must
paths: app/handlers/*.py, app/repo.py
status: active
---
**Decision (2026-11-14):** all database access goes through `app/repo.py`. We took this so the
SQLite to Postgres migration touches one file, and so every write can carry the audit-log trigger
without each handler remembering it. Handlers receive a `OrderRepo` and call methods on it.
Superseding this means superseding it explicitly with a new ADR that marks this one
`status: superseded`.
