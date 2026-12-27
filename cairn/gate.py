"""The gate: does this change keep the team's memory?

Two layers, because they fail differently:
  deterministic  regex checks declared on a rule; always available, no model, no cost
  semantic       a model reads the rule and the diff; needs a model, so it is reported
                 as "unchecked" rather than guessed when none is configured
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .llm import LLM
from .rules import Rule, forbid_hits
from .store import CairnStore

JUDGE_SYSTEM = (
    "You enforce one team coding rule against one code change. Answer with JSON only: "
    '{"violates": true|false, "verdict": "satisfied"|"violated"|"not_applicable", '
    '"evidence": "<file:line and what the change does>", "confidence": "high|medium|low"}. '
    "A violation is a line the change adds or edits that breaks the rule. Existing code the "
    "change does not touch is not a violation. Judge only the specific operation or behaviour the "
    "rule names: if the change does a different thing that the rule does not cover, answer "
    "\"not_applicable\" rather than stretching the rule. When the change follows the rule, say so "
    "and name the line that follows it; that is what a reviewer needs to see."
)


@dataclass
class Finding:
    rule_id: str
    rule_text: str
    status: str  # violation | pass | unchecked | uncited
    source: str  # deterministic | model | contract
    evidence: str = ""
    confidence: str = "high"

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "status": self.status,
            "source": self.source,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "rule": self.rule_text,
        }


@dataclass
class Report:
    task: str
    files: list[str]
    findings: list[Finding] = field(default_factory=list)
    rule_files_added: list[str] = field(default_factory=list)

    @property
    def violations(self) -> list[Finding]:
        return [f for f in self.findings if f.status in ("violation", "uncited")]

    @property
    def passed(self) -> bool:
        return not self.violations

    def to_dict(self) -> dict:
        return {
            "task": self.task,
            "files": self.files,
            "passed": self.passed,
            "violations": [f.to_dict() for f in self.violations],
            "findings": [f.to_dict() for f in self.findings],
            "checked": len([f for f in self.findings if f.status in ("pass", "violation")]),
            "unchecked": len([f for f in self.findings if f.status == "unchecked"]),
        }

    def render(self) -> str:
        head = "PASS" if self.passed else "FAIL"
        lines = [f"# Cairn gate: {head}", "", f"**Task:** {self.task}", ""]
        if self.files:
            lines += ["**Files:** " + ", ".join(f"`{f}`" for f in self.files), ""]
        if self.findings:
            lines += ["| rule | status | how | evidence |", "| --- | --- | --- | --- |"]
            for f in self.findings:
                evidence = f.evidence.replace("|", "\\|")[:160]
                lines.append(f"| {f.rule_id} | {f.status} | {f.source} | {evidence} |")
        else:
            lines.append("_No rule in project memory covers this change._")
        lines.append("")
        return "\n".join(lines)


def parse_diff(diff: str) -> tuple[dict[str, list[str]], list[str]]:
    """Return {path: added lines} and the list of added files."""
    added: dict[str, list[str]] = {}
    added_files: list[str] = []
    current = None
    pending_new = False
    for line in diff.splitlines():
        if line.startswith("diff --git"):
            pending_new = False
            continue
        if line.startswith("new file mode"):
            pending_new = True
            continue
        if line.startswith("+++ b/"):
            current = line[6:].strip()
            added.setdefault(current, [])
            if pending_new:
                added_files.append(current)
                pending_new = False
            continue
        if line.startswith("--- ") or line.startswith("+++ "):
            continue
        if line.startswith("@@") or line.startswith("diff ") or line.startswith("index "):
            continue
        if current and line.startswith("+"):
            added[current].append(line[1:])
    return added, added_files


def _judge(llm: LLM, rule: Rule, diff: str) -> Finding:
    if not llm.available():
        return Finding(rule.id, rule.body, "unchecked", "model", "no model configured")
    user = f"RULE {rule.id}:\n{rule.body}\n\nCHANGE:\n{diff[:12000]}"
    try:
        raw = llm.complete(JUDGE_SYSTEM, user)
    except Exception as exc:  # network, quota, bad key
        return Finding(rule.id, rule.body, "unchecked", "model", f"model error: {exc}")
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        return Finding(rule.id, rule.body, "unchecked", "model", f"unparseable reply: {raw[:120]}")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return Finding(rule.id, rule.body, "unchecked", "model", "bad JSON from model")
    verdict = str(data.get("verdict", "") or "")
    evidence = str(data.get("evidence", ""))
    if verdict and verdict != "not_applicable":
        evidence = f"{verdict}: {evidence}"
    if data.get("violates"):
        return Finding(rule.id, rule.body, "violation", "model",
                       evidence, str(data.get("confidence", "medium")))
    return Finding(rule.id, rule.body, "pass", "model", evidence or "ok",
                   str(data.get("confidence", "high")))


def check(store: CairnStore, task: str, diff: str, citations: list[str] | None = None,
          llm: LLM | None = None, require_citations: bool = True,
          extra_rules: list[Rule] | None = None) -> Report:
    added, added_files = parse_diff(diff)
    paths = list(added.keys())
    report = Report(task=task, files=paths, rule_files_added=added_files)
    if not paths:
        # A diff we cannot read is not a passing change. Failing loudly here is what stops the
        # gate from waving through output that never parsed.
        report.findings.append(Finding("diff", "", "violation", "contract",
                                       "no file paths found in the diff; nothing could be checked"))
        return report

    candidates: dict[str, Rule] = {}
    for rule in store.recall_for(task or "code change", paths):
        candidates[rule.id] = rule
    for rule in extra_rules or []:
        candidates[rule.id] = rule

    contract_on = require_citations and citations is not None
    cited = {c.strip() for c in (citations or []) if c.strip()}

    for rule in candidates.values():
        touching = [p for p in paths if rule.applies_to(p)]
        if not touching:
            continue
        added_lines = [line for p in touching for line in added.get(p, [])]
        hits = forbid_hits(rule, added_lines)
        if hits:
            evidence = "; ".join(f"line {n}: {text.strip()[:100]}" for n, text, _ in hits[:3])
            report.findings.append(Finding(rule.id, rule.body, "violation", "deterministic", evidence))
            continue
        # A judgement is worth having even when the agent also failed to cite the rule: the
        # citation is a contract breach, the judgement is whether the code itself broke it.
        if rule.forbid:
            judgement = Finding(rule.id, rule.body, "pass", "deterministic",
                                "no forbidden pattern in added lines")
        elif rule.severity == "must" and llm is not None:
            judgement = _judge(llm, rule, diff)
        else:
            judgement = Finding(rule.id, rule.body, "pass", "contract",
                                "no mechanical check declared")
        if judgement.status == "violation":
            report.findings.append(judgement)
            continue
        uncited = rule.severity == "must" and contract_on and rule.id not in cited
        if uncited:
            cited_text = ", ".join(sorted(cited)) or "nothing"
            report.findings.append(Finding(rule.id, rule.body, "uncited", "contract",
                                           f"rule binds this change; agent cited {cited_text}; "
                                           f"judgement: {judgement.status} ({judgement.evidence[:80]})"))
            continue
        report.findings.append(judgement)

    _check_supersede(report, added, added_files, store)
    return report


def _check_supersede(report: Report, added: dict[str, list[str]], added_files: list[str],
                     store: CairnStore) -> None:
    """A decision that replaces an old one must mark the old one superseded in the same change."""
    for path in added_files:
        if not (path.endswith(".md") and ("rules" in path or "adr" in path)):
            continue
        body = "\n".join(added.get(path, []))
        match = re.search(r"^supersedes:\s*(\S+)", body, re.M)
        if not match:
            continue
        old_id = match.group(1).strip()
        marked = any(
            re.search(rf"^id:\s*{re.escape(old_id)}\s*$", "\n".join(lines), re.M)
            and re.search(r"^status:\s*superseded", "\n".join(lines), re.M)
            for other, lines in added.items() if other != path
        )
        if not marked:
            report.findings.append(Finding(
                old_id, f"superseded by a rule added in {path}", "violation", "contract",
                f"{path} declares supersedes: {old_id} but {old_id} is not marked status: superseded"))
