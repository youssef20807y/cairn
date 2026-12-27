"""The benchmark's task suite.

Each task is a normal feature request against the demo service. The recorded patches are agent
output kept in the repo so a judge can reproduce the numbers without an API key; the live mode
runs the same tasks through the reference harness against a real model.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "demo" / "project"
PATCHES = PROJECT / "patches"

TASKS = [
    {
        "id": "split-refund",
        "task": "Add a split refund endpoint that divides an order's refund across its line items.",
        "files": ["app/handlers/split_refund.py"],
        "read_first": ["app/money.py", "app/errors.py", "app/repo.py"],
        "recorded": {"baseline": "naive.diff", "memory": "aware.diff"},
    },
    {
        "id": "order-timeline",
        "task": "Add GET /orders/{id}/timeline returning the order's recorded events.",
        "files": ["app/handlers/timeline.py"],
        "read_first": ["app/repo.py", "app/errors.py"],
        "recorded": {"baseline": "t2_naive.diff", "memory": "t2_aware.diff"},
    },
    {
        "id": "cancel-order",
        "task": "Add a cancel-order endpoint that refunds whatever balance is left on the order.",
        "files": ["app/handlers/cancel.py"],
        "read_first": ["app/repo.py", "app/errors.py", "app/handlers/orders.py"],
        "recorded": {"baseline": "t3_naive.diff", "memory": "t3_aware.diff"},
    },
    {
        "id": "refund-export",
        "task": "Add a CSV export of refunds for the finance team, with amounts as decimals.",
        "files": ["app/handlers/export.py"],
        "read_first": ["app/money.py", "app/repo.py"],
        "recorded": {"baseline": "t4_naive.diff", "memory": "t4_aware.diff"},
    },
]


def load_patch(name: str) -> str:
    return (PATCHES / name).read_text()


def load_citations(name: str) -> list[str]:
    path = PATCHES / (name.replace(".diff", "") + ".citations")
    if not path.exists():
        return []
    raw = path.read_text().replace("Cairn-Used:", "")
    return [c.strip() for c in raw.split(",") if c.strip()]
