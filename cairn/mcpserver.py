"""A small MCP server so any coding agent can call Cairn directly.

Speaks MCP over stdio (one JSON-RPC message per line), which is what Claude Code, Codex, Cursor and
the rest expect from a stdio server. Every tool is a thin wrapper over the same functions the CLI
uses, so an agent and the command line share one memory and one gate.

Register it in a client, for example:

    claude mcp add cairn -- python3 -m cairn mcp --root /path/to/project

or in an MCP config:

    {"mcpServers": {"cairn": {"command": "python3",
                              "args": ["-m", "cairn", "mcp", "--root", "/path/to/project"]}}}
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .brief import build_brief, render_brief
from .gate import check
from .llm import get_llm
from .rules import Rule

TOOLS = [
    {
        "name": "cairn_brief",
        "description": ("Read project memory before you change code. Returns the standards, "
                        "decisions and incidents that bind the files you are about to touch, plus "
                        "the citation line the gate will check afterwards."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "What you are about to do."},
                "files": {"type": "array", "items": {"type": "string"},
                          "description": "Repo-relative paths you expect to change."},
            },
            "required": ["task"],
        },
    },
    {
        "name": "cairn_check",
        "description": ("Check a change against project memory before you report it done. Returns "
                        "pass or the rules the change breaks, with the line that breaks them."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "diff": {"type": "string", "description": "A unified diff (git format)."},
                "citations": {"type": "array", "items": {"type": "string"},
                              "description": "The rule ids you followed."},
                "task": {"type": "string"},
            },
            "required": ["diff"],
        },
    },
    {
        "name": "cairn_remember",
        "description": ("Save a decision, standard or incident to the team's memory so every agent "
                        "follows it from now on. Use it when you learn something a future agent "
                        "would otherwise repeat."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "Short stable id, e.g. STD-007 or INC-2027-01-03."},
                "text": {"type": "string"},
                "kind": {"type": "string", "enum": ["standard", "decision", "adr", "incident"]},
                "severity": {"type": "string", "enum": ["must", "should"]},
                "paths": {"type": "array", "items": {"type": "string"}},
                "forbid": {"type": "array", "items": {"type": "string"},
                           "description": "Optional patterns a change must never contain."},
            },
            "required": ["id", "text"],
        },
    },
    {
        "name": "cairn_rules",
        "description": "List every rule currently in project memory, with its scope.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _text(payload) -> dict:
    if not isinstance(payload, str):
        payload = json.dumps(payload, indent=2, default=str)
    return {"content": [{"type": "text", "text": payload}]}


class Server:
    def __init__(self, root: Path):
        self.root = root
        self._store = None

    def store(self):
        if self._store is None:
            from .cli import store_from

            class Args:
                pass

            args = Args()
            args.root = str(self.root)
            args.token = None
            args.url = None
            args.agent = "cairn:mcp"
            self._store = store_from(args)
        return self._store

    def call(self, name: str, args: dict) -> dict:
        if name == "cairn_brief":
            brief = build_brief(self.store(), args.get("task", ""), args.get("files", []))
            return _text(render_brief(brief))
        if name == "cairn_check":
            report = check(self.store(), args.get("task", ""), args.get("diff", ""),
                           citations=args.get("citations"), llm=get_llm())
            payload = json.dumps(report.to_dict(), indent=2, default=str)
            return _text(report.render() + "\n\n" + payload)
        if name == "cairn_remember":
            rule = Rule(id=args["id"], kind=args.get("kind", "decision"),
                        severity=args.get("severity", "should"), body=args["text"],
                        paths=args.get("paths", []), forbid=args.get("forbid", []), source="mcp")
            return _text({"remembered": rule.id, "memory_id": self.store().add_rule(rule)})
        if name == "cairn_rules":
            rows = [{"id": r.id, "severity": r.severity, "paths": r.paths, "status": r.status}
                    for r in self.store().all_rules()]
            return _text(rows)
        raise ValueError(f"unknown tool {name}")

    def handle(self, msg: dict) -> dict | None:
        method = msg.get("method")
        msg_id = msg.get("id")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "cairn", "version": "0.1.0"},
                "instructions": ("Cairn holds this project's memory. Call cairn_brief before you "
                                 "change code, and cairn_check before you say a change is done."),
            }}
        if method in ("notifications/initialized", "notifications/cancelled"):
            return None
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
        if method == "tools/call":
            params = msg.get("params", {})
            try:
                result = self.call(params.get("name", ""), params.get("arguments", {}) or {})
            except Exception as exc:  # report, never crash the server
                return {"jsonrpc": "2.0", "id": msg_id,
                        "result": {"isError": True,
                                   "content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}]}}
            return {"jsonrpc": "2.0", "id": msg_id, "result": result}
        if method in ("ping",):
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
        if msg_id is None:
            return None
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32601, "message": f"unknown method {method}"}}


def serve(root: Path) -> int:
    server = Server(root)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        reply = server.handle(msg)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
    return 0
