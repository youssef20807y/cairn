# Architecture

## The problem Cairn takes seriously

Every team that uses more than one coding agent has three failure modes, and they compound:

1. **Rules drift.** The same standard is copied into `CLAUDE.md`, `.cursorrules`, `AGENTS.md` and a
   Confluence page. They disagree within a month.
2. **Decisions evaporate.** An architecture decision made in one session is a paragraph in a chat
   log. The next agent re-derives it, or contradicts it.
3. **Nothing is enforced.** A rules file is a suggestion. Nothing fails when a change breaks it.

Cairn treats the third as the real problem. Retrieval without enforcement is a suggestion with extra
steps.

## Pieces

```
rules/*.md  --sync-->  Meko datapack  --context_search-->  cairn brief  -->  agent
                            |                                                   |
                            +---- memory_get_all (path binding) ----------------+
                            |                                                   |
                            v                                                   v
                     cairn check  <---- diff + citations ------------------------+
                            |
                            +--> verdict written back as a Meko conversation turn
```

**Rules on disk.** A rule is a markdown file with front matter: `id`, `kind`
(standard/decision/adr/incident), `severity` (must/should), `paths` (globs it governs), optional
`forbid` (patterns the change must not contain), optional `supersedes`, `status`. Git keeps the
history and the review of the rules themselves.

**Memory in Meko.** `cairn sync` writes each rule as a memory whose first line is a compact header:

```
[cairn id: STD-003 | kind: standard | severity: must | paths: app/money.py, app/handlers/*.py | forbid: float( ;; round( | status: active]
Money is integer cents end to end...
```

The header exists because Meko returns metadata on `memory_search` but not on `memory_get_all`, and
the gate needs every binding rule, not just the ones a search ranks. A self-describing memory is the
same record everywhere: readable in the portal, parseable by the gate, and portable to any other
agent that only has MCP.

**Recall.** `cairn brief` merges two sources, because they catch different things:
- every active rule whose declared paths cover a file in play (binding by scope, whether or not a
  search would surface it);
- whatever Meko's `context_search` ranks for the task (an incident with no path scope, a decision
  phrased differently from the task).

It also passes through the knowledge-base bucket and Meko's own `token_savings` figure, so the brief
carries its own cost evidence.

**The gate.** `cairn check` takes a unified diff and the agent's citations and produces one of
`pass`, `violation`, `uncited`, `unchecked` per rule:

| layer | when it runs | what it can say |
| --- | --- | --- |
| deterministic | rule declares `forbid` patterns | exact line that matches |
| model | rule is `must`, has no pattern, a model is configured | `satisfied` / `violated` / `not_applicable` plus the line |
| contract | rule is `must` and binds the change | cited or not |
| supersede | the change adds a rule declaring `supersedes` | the old rule must be marked superseded in the same change |

A diff with no parseable file paths is a failure, not a pass. That one line of code is what stops
the gate from waving through output that never parsed.

**The trace.** The verdict is written into the datapack with `conversation_add_message`, and the
memory operations that produced it were already recorded by Meko. In the portal, one conversation
shows the task, the rules the agent retrieved, the change, and the verdict.

## Why the citation contract is the interesting part

A gate that only detects violations rewards an agent for writing code the gate cannot see. A citation
contract changes the incentive: the agent has to name the rules it believes apply. An agent that
cites a rule it did not follow is caught by the check; an agent that stays silent about a binding rule
is caught by the contract. The failure mode moves from "nobody noticed" to "the change does not land".

## What Cairn deliberately does not do

- It does not auto-merge or auto-fix. It fails a change and says why.
- It does not store rules only in Meko. The repo is the reviewable source of truth; Meko makes it
  shared.
- It does not guess. No model means `unchecked`, not `pass`.
