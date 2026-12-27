#!/usr/bin/env python3
"""Run the benchmark: the same tasks with and without project memory, judged by the gate.

    python -m bench.run --recorded          # reproducible, no model calls, no API key
    python -m bench.run --live --rounds 2   # real agents over Workers AI, with rework rounds
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.tasks import PROJECT, TASKS, load_citations, load_patch  # noqa: E402
from cairn.cli import load_config  # noqa: E402
from cairn.gate import check  # noqa: E402
from cairn.llm import get_llm  # noqa: E402
from cairn.mcp import MekoClient  # noqa: E402
from cairn.store import CairnStore  # noqa: E402


def open_store(agent: str) -> CairnStore:
    cfg = load_config(PROJECT)
    client = MekoClient(datapack_id=cfg.get("datapack_id", ""), agent_id=agent)
    client.connect()
    return CairnStore(client, cfg.get("datapack_id", ""))


def run_recorded(store: CairnStore, judge, tasks) -> list[dict]:
    rows = []
    for task in tasks:
        for mode in ("baseline", "memory"):
            patch = load_patch(task["recorded"][mode])
            citations = load_citations(task["recorded"][mode]) if mode == "memory" else []
            report = check(store, task["task"], patch, citations=citations or None, llm=judge)
            data = report.to_dict()
            store.log_verdict(f"Benchmark {task['id']} ({mode})", report.render(),
                              {"cairn_kind": "benchmark", "task": task["id"], "mode": mode,
                               "passed": data["passed"]})
            rows.append({
                "task": task["id"], "mode": mode, "passed": data["passed"],
                "violations": len(data["violations"]), "checked": data["checked"],
                "unchecked": data["unchecked"],
                "rules": sorted({f["rule_id"] for f in data["violations"]}),
                "tokens": 0, "rounds": 1 + (0 if data["passed"] else 1),
                "violations_round1": len(data["violations"]),
            })
    return rows


def run_live(store: CairnStore, judge, tasks, rounds: int) -> list[dict]:
    from agents.harness import run_task

    coder = get_llm(role="coder")
    if not coder.available():
        raise SystemExit("no coder model configured: set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN")
    rows = []
    for task in tasks:
        for mode in ("baseline", "memory"):
            patch, tokens, used_rounds, report_data = "", 0, 0, {}
            first_round_violations = None
            feedback: list[str] = []
            for round_no in range(1, rounds + 1):
                result = run_task(task, PROJECT, store if mode == "memory" else None, coder, mode,
                                  feedback=feedback or None)
                if result.error:
                    report_data = {"passed": False, "violations": [{"rule_id": result.error}],
                                   "checked": 0, "unchecked": 0}
                    tokens += result.tokens
                    used_rounds = round_no
                    break
                patch = result.patch
                tokens += result.tokens
                report = check(store, task["task"], patch, citations=result.citations or None,
                               llm=judge)
                report_data = report.to_dict()
                used_rounds = round_no
                if first_round_violations is None:
                    first_round_violations = len(report_data["violations"])
                if report.passed:
                    break
                feedback = [f"{f['rule_id']}: {f['evidence'][:200]}" for f in report_data["violations"]]
            store.log_verdict(f"Benchmark {task['id']} ({mode})", f"rounds={used_rounds}\n{patch[:4000]}",
                              {"cairn_kind": "benchmark", "task": task["id"], "mode": mode,
                               "passed": report_data.get("passed"), "rounds": used_rounds,
                               "tokens": tokens})
            rows.append({
                "task": task["id"], "mode": mode, "passed": report_data.get("passed", False),
                "violations": len(report_data.get("violations", [])),
                "checked": report_data.get("checked", 0),
                "unchecked": report_data.get("unchecked", 0),
                "rules": sorted({f["rule_id"] for f in report_data.get("violations", [])}),
                "tokens": tokens, "rounds": used_rounds,
                "violations_round1": first_round_violations if first_round_violations is not None
                else len(report_data.get("violations", [])),
            })
    return rows


def render_markdown(rows: list[dict], mode_label: str) -> str:
    by_task: dict[str, dict[str, dict]] = {}
    for row in rows:
        by_task.setdefault(row["task"], {})[row["mode"]] = row
    lines = [
        "# Cairn benchmark",
        "",
        f"Mode: {mode_label}. Judge: the gate (deterministic checks plus the model layer when available).",
        "",
        "| task | without memory | with memory | violations, first round (without / with) | rounds (without / with) | tokens without | tokens with |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    totals = {"violations_before": 0, "violations_after": 0, "tokens_before": 0, "tokens_after": 0,
              "pass_before": 0, "pass_after": 0, "rounds_before": 0, "rounds_after": 0}
    for task_id, modes in by_task.items():
        before = modes.get("baseline", {})
        after = modes.get("memory", {})
        totals["violations_before"] += before.get("violations_round1", before.get("violations", 0))
        totals["violations_after"] += after.get("violations_round1", after.get("violations", 0))
        totals["rounds_before"] += before.get("rounds", 1)
        totals["rounds_after"] += after.get("rounds", 1)
        totals["tokens_before"] += before.get("tokens", 0)
        totals["tokens_after"] += after.get("tokens", 0)
        totals["pass_before"] += 1 if before.get("passed") else 0
        totals["pass_after"] += 1 if after.get("passed") else 0
        lines.append(
            f"| {task_id} | {'pass' if before.get('passed') else 'fail'} "
            f"| {'pass' if after.get('passed') else 'fail'} "
            f"| {before.get('violations_round1', before.get('violations', 0))} / "
            f"{after.get('violations_round1', after.get('violations', 0))} "
            f"| {before.get('rounds', 1)} / {after.get('rounds', 1)} "
            f"| {before.get('tokens', 0)} | {after.get('tokens', 0)} |"
        )
    lines += [
        f"| **total** | {totals['pass_before']}/{len(by_task)} pass | {totals['pass_after']}/{len(by_task)} pass "
        f"| **{totals['violations_before']} / {totals['violations_after']}** "
        f"| **{totals['rounds_before']} / {totals['rounds_after']}** "
        f"| {totals['tokens_before']} | {totals['tokens_after']} |",
        "",
        "A run without memory is the same agent, same model, same task, with the brief removed.",
        "A violation is a rule in project memory that the change breaks, or a must-rule the agent",
        "did not cite. Tokens are what the agent spent on model calls across all rounds.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="run real agents (needs a model)")
    parser.add_argument("--recorded", action="store_true", help="judge the recorded agent output")
    parser.add_argument("--rounds", type=int, default=2, help="max rework rounds in live mode")
    parser.add_argument("--only", default="", help="comma separated task ids")
    parser.add_argument("--out", default="bench/results")
    args = parser.parse_args()

    tasks = TASKS
    if args.only:
        wanted = {t.strip() for t in args.only.split(",")}
        tasks = [t for t in TASKS if t["id"] in wanted]

    store = open_store("cairn:bench")
    judge = get_llm(role="judge")
    mode_label = "live agents" if args.live else "recorded agent output"
    rows = run_live(store, judge, tasks, args.rounds) if args.live else run_recorded(store, judge, tasks)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(rows, indent=2) + "\n")
    markdown = render_markdown(rows, mode_label)
    out.with_suffix(".md").write_text(markdown)
    print(markdown)
    print(f"wrote {out.with_suffix('.md')} and {out.with_suffix('.json')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
