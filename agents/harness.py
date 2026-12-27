"""A reference coding agent, so the benchmark can run with or without project memory.

This is deliberately small: read the task, optionally ask Cairn for a brief, ask a model for a
patch, write the patch, then let the gate judge it. The point of the harness is that the only
difference between a run with memory and a run without is whether Cairn's brief was in the prompt.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from cairn.llm import LLM
from cairn.store import CairnStore

SYSTEM = (
    "You are a senior engineer on a small Python service. You get a task and the current files. "
    "Reply with one unified diff only, in git format, starting with 'diff --git'. Create new files "
    "with 'new file mode 100644' and '--- /dev/null'. No prose outside the diff, except one final "
    "line beginning with 'Cairn-Used:' when the brief asks for it."
)


@dataclass
class RunResult:
    task_id: str
    mode: str  # memory | baseline
    patch: str = ""
    citations: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    prompt_chars: int = 0
    error: str = ""
    gate: dict = field(default_factory=dict)

    @property
    def tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def _read_repo(repo: Path, files: list[str]) -> str:
    chunks = []
    for rel in files:
        path = repo / rel
        if path.exists():
            chunks.append(f"--- {rel} ---\n{path.read_text()}")
    return "\n\n".join(chunks)


def _extract_diff(text: str) -> str:
    """Take the patch out of the reply. If there is no patch, return "" so the caller reports it."""
    start = text.find("diff --git")
    if start == -1:
        return ""
    return text[start:].strip() + "\n"


def _extract_citations(text: str) -> list[str]:
    match = re.search(r"Cairn-Used:\s*(.+)", text)
    if not match:
        return []
    raw = match.group(1).strip().strip("`")
    return [c.strip() for c in raw.split(",") if c.strip() and c.strip().lower() != "none"]


def run_task(task: dict, repo: Path, store: CairnStore | None, llm: LLM,
             mode: str = "memory", feedback: list[str] | None = None) -> RunResult:
    """mode='memory' prepends Cairn's brief; mode='baseline' gives the model only the task."""
    result = RunResult(task_id=task["id"], mode=mode)
    files = task["files"]
    context = _read_repo(repo, files + task.get("read_first", []))
    brief_text = ""
    if mode == "memory" and store is not None:
        from cairn.brief import build_brief, render_brief
        brief = build_brief(store, task["task"], files)
        brief_text = render_brief(brief)

    user = ""
    if brief_text:
        user += f"{brief_text}\n\n"
    user += f"## Task\n{task['task']}\n\n## Current files\n{context}\n"
    if feedback:
        user += ("\n## Your previous attempt failed the gate. Fix every item and return the "
                 "corrected diff only.\n" + "\n".join(f"- {item}" for item in feedback) + "\n")
    result.prompt_chars = len(SYSTEM) + len(user)

    if not llm.available():
        result.error = "no model configured"
        return result
    try:
        raw = llm.complete(SYSTEM, user, max_tokens=1600)
    except Exception as exc:
        result.error = f"model error: {exc}"
        return result

    result.patch = _extract_diff(raw)
    if not result.patch:
        result.error = f"model returned no diff: {raw[:200]}"
    result.citations = _extract_citations(raw)
    usage = getattr(llm, "last_usage", None) or {}
    result.prompt_tokens = int(usage.get("prompt_tokens", 0))
    result.completion_tokens = int(usage.get("completion_tokens", 0))
    if not result.prompt_tokens:
        # estimate when the provider does not report usage: ~4 characters per token
        result.prompt_tokens = len(SYSTEM + user) // 4
        result.completion_tokens = len(raw) // 4
    return result
