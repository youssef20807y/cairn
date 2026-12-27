"""cairn command line: seed memory, brief an agent, gate a change, read the metrics."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .brief import build_brief, render_brief
from .gate import check
from .llm import get_llm
from .mcp import MekoClient, MekoError
from .rules import Rule
from .store import CairnStore

CONFIG_DIR = ".cairn"


def _config_path(root: Path) -> Path:
    return root / CONFIG_DIR / "config.json"


def load_config(root: Path) -> dict:
    path = _config_path(root)
    if path.exists():
        return json.loads(path.read_text())
    return {}


def save_config(root: Path, cfg: dict) -> None:
    path = _config_path(root)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(cfg, indent=2) + "\n")


def store_from(args) -> CairnStore:
    root = Path(args.root).resolve()
    cfg = load_config(root)
    token = (getattr(args, "token", None) or os.environ.get("MEKO_TOKEN")
             or cfg.get("token") or "")
    if not token:
        token_file = root / CONFIG_DIR / "token"
        if token_file.exists():
            token = token_file.read_text().strip()
    client = MekoClient(
        url=getattr(args, "url", None) or cfg.get("url") or os.environ.get("MEKO_MCP_URL"),
        token=token,
        datapack_id=cfg.get("datapack_id", ""),
        agent_id=getattr(args, "agent", None) or "cairn:cli",
    )
    client.connect()
    return CairnStore(client, cfg.get("datapack_id", ""))


def cmd_init(args) -> int:
    root = Path(args.root).resolve()
    store = store_from(args)
    datapack = args.datapack or root.name
    dp_id = store.ensure_datapack(datapack, f"Cairn project memory for {datapack}")
    cfg = load_config(root)
    cfg.update({"datapack_name": datapack, "datapack_id": dp_id,
                "url": store.client.url, "rules_dir": str(Path(args.rules).resolve())})
    save_config(root, cfg)
    print(f"datapack  {datapack}  {dp_id}")
    if args.rules:
        seeded = store.seed(Path(args.rules))
        print(f"seeded    {len(seeded)} rules")
        for entry in seeded:
            print(f"  {entry['id']:<10} memory {entry['memory_id'][:8]}  kb {str(entry.get('kb'))[:60]}")
    return 0


def cmd_brief(args) -> int:
    store = store_from(args)
    files = [f for f in (args.files or "").split(",") if f]
    brief = build_brief(store, args.task, files)
    text = render_brief(brief)
    if args.out:
        Path(args.out).write_text(text)
        print(f"wrote {args.out} ({len(brief['rules'])} rules)")
    else:
        print(text)
    return 0


def cmd_check(args) -> int:
    store = store_from(args)
    diff = Path(args.diff).read_text() if args.diff and args.diff != "-" else sys.stdin.read()
    citations = None
    if args.citations is not None:
        citations = [c for c in args.citations.split(",") if c]
    elif args.citations_file:
        raw = Path(args.citations_file).read_text()
        citations = [c.strip() for c in raw.replace("Cairn-Used:", "").split(",") if c.strip()]
    llm = get_llm(args.llm) if args.llm != "none" else get_llm("none")
    report = check(store, args.task or "", diff, citations=citations, llm=llm,
                   require_citations=not args.no_citations)
    payload = report.to_dict()
    store.log_verdict(
        f"Gate: {args.task}",
        report.render(),
        {"cairn_kind": "gate-verdict", "passed": payload["passed"],
         "violations": len(payload["violations"]), "files": payload["files"]},
    )
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(report.render())
    return 0 if report.passed else 1


def cmd_remember(args) -> int:
    store = store_from(args)
    rule = Rule(id=args.id, kind=args.kind, severity=args.severity, body=args.text,
                paths=[p for p in (args.paths or "").split(",") if p],
                forbid=[p for p in (args.forbid or "").split(",") if p],
                supersedes=args.supersedes or "", source=args.source or "cli")
    mid = store.add_rule(rule)
    print(f"remembered {rule.id} as {mid}")
    return 0


def cmd_sync(args) -> int:
    store = store_from(args)
    rows = store.sync(Path(args.rules))
    for row in rows:
        print(f"{row['id']:<14} {row['action']:<8} {str(row['memory_id'])[:8]}")
    return 0


def cmd_metrics(args) -> int:
    store = store_from(args)
    print(json.dumps(store.metrics(args.days), indent=2))
    return 0


def cmd_promote(args) -> int:
    store = store_from(args)
    ids = [i for i in args.ids.split(",") if i]
    print(json.dumps(store.promote(ids), indent=2))
    return 0


def cmd_status(args) -> int:
    store = store_from(args)
    print(json.dumps({
        "url": store.client.url,
        "datapack_id": store.client.datapack_id or "(default)",
        "conversation_id": store.client.conversation_id,
        "tools": len(store.client.tools()),
    }, indent=2))
    return 0


def cmd_mcp(args) -> int:
    from .mcpserver import serve
    return serve(Path(args.root).resolve())


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cairn", description="Project memory every coding agent shares.")
    p.add_argument("--root", default=".", help="project root (default: .)")
    p.add_argument("--url", default=None, help="Meko MCP url")
    p.add_argument("--token", default=None, help="Meko token (or MEKO_TOKEN)")
    p.add_argument("--agent", default=None, help="agent id recorded in Meko traces")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="create the datapack and seed project rules")
    s.add_argument("--datapack", default=None)
    s.add_argument("--rules", default="rules")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("brief", help="print the memory brief for a task")
    s.add_argument("--task", required=True)
    s.add_argument("--files", default="")
    s.add_argument("--out", default=None)
    s.set_defaults(func=cmd_brief)

    s = sub.add_parser("check", help="gate a diff against project memory")
    s.add_argument("--task", default="")
    s.add_argument("--diff", default="-")
    s.add_argument("--citations", default=None, help="comma separated rule ids the agent cited")
    s.add_argument("--citations-file", default=None)
    s.add_argument("--llm", default="auto", choices=["auto", "openai", "anthropic", "none"])
    s.add_argument("--no-citations", action="store_true")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("remember", help="store a rule, decision or incident")
    s.add_argument("--id", required=True)
    s.add_argument("--text", required=True)
    s.add_argument("--kind", default="decision")
    s.add_argument("--severity", default="should")
    s.add_argument("--paths", default="")
    s.add_argument("--forbid", default="")
    s.add_argument("--supersedes", default="")
    s.add_argument("--source", default="")
    s.set_defaults(func=cmd_remember)

    s = sub.add_parser("sync", help="write the rule files into memory (update or add)")
    s.add_argument("--rules", default="rules")
    s.set_defaults(func=cmd_sync)

    s = sub.add_parser("metrics", help="datapack context metrics from Meko")
    s.add_argument("--days", type=int, default=0)
    s.set_defaults(func=cmd_metrics)

    s = sub.add_parser("promote", help="promote private memories into collective memory")
    s.add_argument("--ids", required=True)
    s.set_defaults(func=cmd_promote)

    s = sub.add_parser("mcp", help="run an MCP server over stdio so coding agents can call Cairn")
    s.set_defaults(func=cmd_mcp)

    s = sub.add_parser("status", help="connection status")
    s.set_defaults(func=cmd_status)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except MekoError as exc:
        print(f"meko error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
