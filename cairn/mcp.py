"""Minimal MCP (Model Context Protocol) client for Meko.

Speaks streamable HTTP JSON-RPC to a Meko server: local (http://127.0.0.1:7777/mcp)
or Meko Cloud (https://mcp.mekodata.ai/mcp). Standard library only.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class MekoError(RuntimeError):
    pass


class MekoClient:
    def __init__(self, url: str | None = None, token: str | None = None,
                 datapack_id: str | None = None, agent_id: str = "cairn:cli",
                 timeout: int = 120):
        self.url = url or os.environ.get("MEKO_MCP_URL", "http://127.0.0.1:7777/mcp")
        self.token = token or os.environ.get("MEKO_TOKEN", "")
        self.datapack_id = datapack_id or os.environ.get("MEKO_DATAPACK_ID", "")
        self.agent_id = agent_id
        self.timeout = timeout
        self._id = 0
        self._ready = False
        self.conversation_id: str | None = None

    # --- transport -----------------------------------------------------
    def _post(self, payload: dict) -> dict:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(self.url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json, text/event-stream")
        req.add_header("User-Agent", "cairn/0.1")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                raw = r.read().decode()
                ctype = r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            raise MekoError(f"HTTP {e.code} from Meko: {body[:600]}") from None
        except urllib.error.URLError as e:
            raise MekoError(f"Cannot reach Meko at {self.url}: {e.reason}") from None
        if "text/event-stream" in ctype:
            for line in raw.splitlines():
                if line.startswith("data:"):
                    chunk = line[5:].strip()
                    if chunk:
                        msg = json.loads(chunk)
                        if msg.get("id") == payload.get("id"):
                            return msg
            raise MekoError(f"No JSON-RPC reply in SSE stream: {raw[:300]}")
        return json.loads(raw)

    def _rpc(self, method: str, params: dict) -> dict:
        self._id += 1
        msg = self._post({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})
        if "error" in msg:
            raise MekoError(f"{method} failed: {msg['error']}")
        return msg.get("result", {})

    def connect(self) -> "MekoClient":
        if self._ready:
            return self
        self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "cairn", "version": "0.1"},
        })
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        except Exception:
            pass
        self._ready = True
        if not self.conversation_id:
            self.start_conversation()
        return self

    def start_conversation(self, title: str = "cairn session", session_id: str | None = None) -> str:
        """Open a Meko conversation. Every call in a run carries its id, so the trace is one unit."""
        res = self.tool("conversation_create", title=title, session_id=session_id)
        if isinstance(res, dict) and res.get("id"):
            self.conversation_id = res["id"]
        return self.conversation_id or ""

    # --- tools ---------------------------------------------------------
    def tool(self, _tool_name: str, **args: Any) -> Any:
        self.connect()
        if self.datapack_id and "datapack_id" not in args:
            args["datapack_id"] = self.datapack_id
        if self.agent_id and "agent_id" not in args:
            args["agent_id"] = self.agent_id
        if self.conversation_id and "conversation_id" not in args:
            args["conversation_id"] = self.conversation_id
        args = {k: v for k, v in args.items() if v is not None}
        res = self._rpc("tools/call", {"name": _tool_name, "arguments": args})
        parts = [c.get("text", "") for c in res.get("content", []) if c.get("type") == "text"]
        text = "\n".join(parts).strip()
        if res.get("isError"):
            raise MekoError(f"{_tool_name}: {text}")
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def tools(self) -> list[str]:
        return [t["name"] for t in self.connect()._rpc("tools/list", {}).get("tools", [])]
