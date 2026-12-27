"""Cairn's memory store, backed by Meko.

Everything Cairn knows lives in one Meko datapack: rules as memories (carrying metadata the
gate reads), the rule documents as knowledge-base files, and each run's verdict as a
conversation turn so the portal shows the decision trail.
"""
from __future__ import annotations

import json
from pathlib import Path

from .mcp import MekoClient, MekoError
from .rules import Rule, load_rules


class CairnStore:
    def __init__(self, client: MekoClient, datapack_id: str = ""):
        self.client = client
        self.datapack_id = datapack_id or client.datapack_id

    # --- datapack ------------------------------------------------------
    def ensure_datapack(self, name: str, description: str = "") -> str:
        for dp in self.client.tool("datapack_list") or []:
            if dp.get("datapack_name") == name:
                self.datapack_id = dp["datapack_id"]
                self.client.datapack_id = self.datapack_id
                return self.datapack_id
        res = self.client.tool("datapack_create", name=name, description=description or f"Cairn: {name}")
        self.datapack_id = (res or {}).get("datapack_id") or (res or {}).get("id") or ""
        self.client.datapack_id = self.datapack_id
        return self.datapack_id

    # --- rules ---------------------------------------------------------
    def add_rule(self, rule: Rule, commit: str = "") -> str:
        text = rule.render()
        meta = rule.to_metadata()
        if commit:
            meta["cairn_commit"] = commit
        res = self.client.tool("memory_add", text=text, metadata=json.dumps(meta))
        try:
            return res["results"][0]["id"]
        except (KeyError, IndexError, TypeError):
            return ""

    def existing_ids(self) -> set[str]:
        ids = set()
        for rule in self.search("cairn rule standard decision incident", limit=50):
            if rule.id:
                ids.add(rule.id)
        return ids

    def seed(self, rules_dir: Path, upload_docs: bool = True) -> list[dict]:
        rules = load_rules(rules_dir)
        known = self.existing_ids()
        out = []
        for rule in rules:
            if rule.id in known:
                out.append({"id": rule.id, "memory_id": "(already stored)", "kind": rule.kind,
                            "kb": "(skipped: memory exists)"})
                continue
            mid = self.add_rule(rule)
            entry = {"id": rule.id, "memory_id": mid, "kind": rule.kind}
            if upload_docs:
                try:
                    entry["kb"] = self.upload_doc(rules_dir / rule.source)
                except MekoError as e:
                    entry["kb"] = f"skipped: {e}"
            out.append(entry)
        return out

    def upload_doc(self, path: Path) -> dict:
        tools = self.client.tools()
        if "knowledgebase_upload_file" in tools:
            return self.client.tool("knowledgebase_upload_file", path=str(path.resolve()))
        return self._upload_doc_cloud(path)

    def _upload_doc_cloud(self, path: Path) -> dict:
        """Meko Cloud: ask for a presigned URL, then PUT the bytes ourselves."""
        import base64
        import hashlib
        import urllib.request

        raw = path.read_bytes()
        head = base64.b64encode(raw[:3072]).decode()
        res = self.client.tool(
            "knowledgebase_upload_document",
            filename=path.name,
            size=len(raw),
            content_hash=hashlib.sha256(raw).hexdigest(),
            content_head_base64=head,
        )
        if not isinstance(res, dict) or res.get("already_uploaded"):
            return res if isinstance(res, dict) else {"status": "unknown"}
        url = res.get("upload_url") or res.get("url")
        if url:
            req = urllib.request.Request(url, data=raw, method="PUT")
            req.add_header("Content-Type", "text/markdown")
            with urllib.request.urlopen(req, timeout=120):
                pass
        key = res.get("key") or res.get("document_key")
        status = {}
        for _ in range(30):
            status = self.client.tool("knowledgebase_document_status", document_key=key) or {}
            if status.get("state") in ("completed", "failed", "abandoned", "oversized"):
                break
            import time
            time.sleep(2)
        return status

    # --- recall --------------------------------------------------------
    def rule_index(self) -> dict[str, str]:
        """cairn rule id -> Meko memory id, so a rule can be updated in place."""
        index: dict[str, str] = {}
        page = 1
        while True:
            res = self.client.tool("memory_get_all", page=page, page_size=100) or {}
            for item in res.get("memories", []):
                rule = Rule.from_text(item.get("data") or "")
                if rule.id:
                    index[rule.id] = item.get("id", "")
            if page >= int(res.get("total_pages") or 1):
                break
            page += 1
        return index

    def sync(self, rules_dir: Path, upload_docs: bool = True) -> list[dict]:
        """Write the rule files into memory: update what changed, add what is new."""
        index = self.rule_index()
        out = []
        for rule in load_rules(rules_dir):
            mid = index.get(rule.id)
            if mid:
                self.client.tool("memory_update", memory_id=mid, text=rule.render())
                out.append({"id": rule.id, "memory_id": mid, "action": "updated"})
            else:
                out.append({"id": rule.id, "memory_id": self.add_rule(rule), "action": "added"})
            if upload_docs:
                try:
                    self.upload_doc(rules_dir / rule.source)
                except MekoError:
                    pass
        return out

    def all_rules(self) -> list[Rule]:
        """Every rule in the datapack, paged. memory_get_all does not count against the search quota."""
        rules: list[Rule] = []
        page = 1
        while True:
            res = self.client.tool("memory_get_all", page=page, page_size=100) or {}
            for item in res.get("memories", []):
                text = item.get("data") or ""
                rule = Rule.from_text(text)
                if rule.id:
                    rules.append(rule)
            total_pages = int(res.get("total_pages") or 1)
            if page >= total_pages:
                break
            page += 1
        return rules

    def search(self, query: str, limit: int = 15, filters: dict | None = None) -> list[Rule]:
        args = {"query": query, "limit": limit}
        if filters:
            args["filters"] = json.dumps(filters)
        res = self.client.tool("memory_search", **args) or {}
        rules = []
        for item in res.get("results", []):
            text = item.get("memory") or item.get("text") or ""
            meta = item.get("metadata") or {}
            if isinstance(meta, str):
                try:
                    meta = json.loads(meta)
                except json.JSONDecodeError:
                    meta = {}
            rule = Rule.from_text(text)
            if not rule.id:
                rule = Rule.from_metadata(text, meta)
            rule.score = item.get("score", 0.0)  # type: ignore[attr-defined]
            rules.append(rule)
        return rules

    def recall_for(self, task: str, paths: list[str], limit: int = 15) -> list[Rule]:
        """Rules that bind this task and these files.

        Two sources, because they catch different things: every rule whose declared paths cover a
        file in play (a rule that binds is binding whether or not a search would surface it), plus
        whatever Meko's hybrid search ranks for the task (an incident with no path scope, a
        decision phrased differently from the task).
        """
        seen: dict[str, Rule] = {}
        for rule in self.all_rules():
            if rule.status != "active":
                continue
            if not paths or not rule.paths or any(rule.applies_to(p) for p in paths):
                seen[rule.id] = rule
        for rule in self.search(task + "\n" + "\n".join(paths), limit=limit):
            if rule.status != "active" or not rule.id:
                continue
            if rule.id not in seen:
                seen[rule.id] = rule
        return sorted(seen.values(), key=lambda r: (r.severity != "must", -getattr(r, "score", 0)))

    def context(self, query: str, limit: int = 8) -> dict:
        return self.client.tool("context_search", query=query, limit=limit) or {}

    def recall(self, task: str, paths: list[str], limit: int = 8) -> dict:
        """One Meko context_search plus the path-bound rules, for the agent's brief.

        The brief is where breadth pays: the agent needs every rule whose scope covers the files,
        plus whatever the hybrid search ranks for the task, plus knowledge-base passages. Meko
        reports what that lookup saved against sending the whole datapack, which is the number we
        quote in the evidence.
        """
        bound: dict[str, Rule] = {}
        for rule in self.all_rules():
            if rule.status == "active" and (not paths or not rule.paths
                                            or any(rule.applies_to(p) for p in paths)):
                bound[rule.id] = rule
        res = self.context(task + "\n" + "\n".join(paths), limit=limit)
        buckets = res.get("results", {}) if isinstance(res, dict) else {}
        for item in buckets.get("memory", []):
            rule = Rule.from_text(item.get("memory") or item.get("text") or "")
            if rule.id and rule.status == "active" and rule.id not in bound:
                rule.score = item.get("score", 0.0)  # type: ignore[attr-defined]
                bound[rule.id] = rule
        docs = buckets.get("knowledge_base", [])
        rules = sorted(bound.values(), key=lambda r: (r.severity != "must", -getattr(r, "score", 0)))
        return {
            "rules": rules,
            "docs": docs,
            "savings": res.get("token_savings", {}) if isinstance(res, dict) else {},
            "source_status": {k: ("ok" if v else "empty") for k, v in buckets.items()},
        }

    def kb_search(self, query: str, limit: int = 5) -> dict:
        return self.client.tool("knowledgebase_search", query=query, limit=limit) or {}

    # --- trail ---------------------------------------------------------
    def log_verdict(self, prompt: str, verdict_markdown: str, metadata: dict) -> None:
        try:
            self.client.tool("conversation_add_message", input=prompt,
                             output=verdict_markdown, metadata=json.dumps(metadata))
        except MekoError:
            pass

    def metrics(self, days: int = 0) -> dict:
        return self.client.tool("datapack_metrics", days=days) or {}

    def promote(self, memory_ids: list[str]) -> dict:
        return self.client.tool("memory_promote", memory_ids=memory_ids) or {}
