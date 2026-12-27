"""Rule records: the unit Cairn stores in Meko and enforces at the gate.

A rule is a small markdown file with front matter:

    ---
    id: STD-003
    kind: standard            # standard | adr | incident | decision
    severity: must            # must | should
    paths: app/handlers/*.py  # comma separated globs; empty means repo-wide
    forbid: raise ValueError|HTTPException(400   # optional regex on added lines
    supersedes: ADR-001       # optional
    status: active
    ---
    Body text. This is what agents read and what the gate judges against.
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Rule:
    id: str
    kind: str
    severity: str
    body: str
    paths: list[str] = field(default_factory=list)
    forbid: list[str] = field(default_factory=list)
    supersedes: str = ""
    status: str = "active"
    source: str = ""

    def applies_to(self, path: str) -> bool:
        if not self.paths:
            return True
        return any(fnmatch.fnmatch(path, pat.strip()) for pat in self.paths)

    def to_metadata(self) -> dict:
        return {
            "cairn_id": self.id,
            "cairn_kind": self.kind,
            "cairn_severity": self.severity,
            "cairn_paths": ",".join(self.paths),
            "cairn_forbid": "||".join(self.forbid),
            "cairn_supersedes": self.supersedes,
            "cairn_status": self.status,
            "cairn_source": self.source,
        }

    @classmethod
    def from_metadata(cls, text: str, md: dict) -> "Rule":
        return cls(
            id=md.get("cairn_id", ""),
            kind=md.get("cairn_kind", "standard"),
            severity=md.get("cairn_severity", "should"),
            body=text,
            paths=[p for p in md.get("cairn_paths", "").split(",") if p],
            forbid=[p for p in md.get("cairn_forbid", "").split("||") if p],
            supersedes=md.get("cairn_supersedes", ""),
            status=md.get("cairn_status", "active"),
            source=md.get("cairn_source", ""),
        )

    def header(self) -> str:
        """One self-describing line, so a memory carries its own enforcement data.

        Meko returns metadata on memory_search but not on memory_get_all, so anything the gate
        needs must survive inside the text itself.
        """
        fields = [f"id: {self.id}", f"kind: {self.kind}", f"severity: {self.severity}"]
        if self.paths:
            fields.append("paths: " + ", ".join(self.paths))
        if self.forbid:
            fields.append("forbid: " + " ;; ".join(self.forbid))
        if self.supersedes:
            fields.append(f"supersedes: {self.supersedes}")
        fields.append(f"status: {self.status}")
        return "[cairn " + " | ".join(fields) + "]"

    def render(self) -> str:
        return f"{self.header()}\n{self.body.strip()}"

    @classmethod
    def from_text(cls, text: str) -> "Rule":
        """Parse a stored memory back into a rule, header or not."""
        header = ""
        body = text
        match = re.match(r"^\[cairn ([^\]]*)\]\s*\n?", text)
        if match:
            header = match.group(1)
            body = text[match.end():]
        fields: dict[str, str] = {}
        for part in header.split("|"):
            key, _, value = part.partition(":")
            fields[key.strip()] = value.strip()
        forbid = [f.strip() for f in fields.get("forbid", "").split(";;") if f.strip()]
        return cls(
            id=fields.get("id", ""),
            kind=fields.get("kind", "standard"),
            severity=fields.get("severity", "should"),
            body=body.strip(),
            paths=[p.strip() for p in fields.get("paths", "").split(",") if p.strip()],
            forbid=forbid,
            supersedes=fields.get("supersedes", ""),
            status=fields.get("status", "active"),
        )


def _parse_front_matter(raw: str) -> tuple[dict, str]:
    if not raw.startswith("---"):
        return {}, raw
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw
    meta: dict[str, str] = {}
    for line in parts[1].strip().splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        key, _, value = line.partition(":")
        value = value.split(" #")[0].strip().strip('"').strip("'")
        meta[key.strip()] = value
    return meta, parts[2].lstrip("\n")


def load_rule_file(path: Path) -> Rule:
    meta, body = _parse_front_matter(path.read_text())
    meta.setdefault("id", path.stem.upper())
    meta.setdefault("kind", "adr" if path.parent.name == "adr" else "standard")
    meta.setdefault("severity", "must")
    rule = Rule.from_metadata(body.strip(), {f"cairn_{k}": v for k, v in meta.items()})
    rule.source = str(path.name)
    return rule


def load_rules(root: Path) -> list[Rule]:
    files = sorted(list(root.glob("*.md")) + list(root.glob("adr/*.md")))
    rules = []
    for f in files:
        if f.name.lower() == "readme.md":
            continue
        rule = load_rule_file(f)
        rule.source = str(f.relative_to(root))
        rules.append(rule)
    return rules


def compile_pattern(pattern: str) -> re.Pattern | None:
    """A declared pattern is a regex when it compiles, and a literal string when it does not.

    Most rules are written the way a person writes them ("raise ValueError("), which is not a
    valid regex. Falling back to a literal match keeps the rule working instead of silently
    dropping the check.
    """
    try:
        return re.compile(pattern)
    except re.error:
        try:
            return re.compile(re.escape(pattern))
        except re.error:
            return None


def forbid_hits(rule: Rule, added_lines: list[str]) -> list[tuple[int, str, str]]:
    """Deterministic check: return (lineno, line, pattern) for every forbidden pattern hit."""
    hits = []
    for pattern in rule.forbid:
        rx = compile_pattern(pattern)
        if rx is None:
            continue
        for i, line in enumerate(added_lines, start=1):
            if rx.search(line):
                hits.append((i, line.rstrip(), pattern))
    return hits
