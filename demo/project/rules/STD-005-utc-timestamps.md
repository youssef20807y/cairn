---
id: STD-005
kind: standard
severity: should
paths: app/*
forbid: datetime.now(||utcnow(
---
Timestamps are stored and returned as UTC ISO-8601 with an explicit `+00:00` offset. Use
`datetime.now(timezone.utc)`, never a naive `datetime.now()`.
