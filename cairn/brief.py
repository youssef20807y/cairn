"""Build the brief an agent reads before it touches code.

The brief is the memory handoff: the rules that govern the files in play, the incidents that
cost the team time before, and the citation contract the gate will check afterwards.
"""
from __future__ import annotations

from .rules import Rule
from .store import CairnStore


def build_brief(store: CairnStore, task: str, files: list[str], limit: int = 8) -> dict:
    recalled = store.recall(task, files, limit=limit)
    rules = recalled["rules"]
    return {
        "task": task,
        "files": files,
        "rules": rules,
        "must": [r for r in rules if r.severity == "must"],
        "should": [r for r in rules if r.severity != "must"],
        "doc_hits": recalled["docs"],
        "savings": recalled["savings"],
        "source_status": recalled["source_status"],
    }


def render_brief(brief: dict) -> str:
    lines = ["# Cairn brief", "", f"**Task:** {brief['task']}", ""]
    if brief["files"]:
        lines += ["**Files in play:** " + ", ".join(f"`{f}`" for f in brief["files"]), ""]
    lines += ["## Rules that bind this change", ""]
    if not brief["must"] and not brief["should"]:
        lines += ["_No rule in project memory covers these files._", ""]
    for rule in brief["must"]:
        lines.append(f"- **{rule.id}** (must) {rule.body.strip()}")
    for rule in brief["should"]:
        lines.append(f"- {rule.id} (should) {rule.body.strip()}")
    if brief["doc_hits"]:
        lines += ["", "## From the knowledge base", ""]
        for hit in brief["doc_hits"][:5]:
            text = hit.get("chunk_text") or hit.get("content") or hit.get("text") or ""
            text = " ".join(str(text).split())
            if text:
                lines.append(f"- {text[:400]}")
    savings = brief.get("savings") or {}
    if savings.get("tokens_saved"):
        lines += ["", f"_Meko returned this brief for {savings.get('total_tokens', 0)} tokens, "
                      f"{savings.get('tokens_saved', 0)} fewer than sending the datapack._"]
    cited = ", ".join(r.id for r in brief["must"])
    lines += [
        "",
        "## Citation contract",
        "",
        "End your work with one line naming the rules you followed:",
        "",
        f"`Cairn-Used: {cited or 'none'}`",
        "",
        "The gate fails the change if a must rule that covers these files is violated, or if you",
        "leave out a must rule you were bound by without saying why.",
        "",
    ]
    return "\n".join(lines)
