# Cairn

**Project memory that every coding agent shares, and the gate enforces.**

Cairn is a ContextCon entry (theme: *One Memory, Every Coding Agent*) built on [Meko](https://docs.mekodata.ai) by YugabyteDB.

Claude Code, Codex, Cursor and a home-grown harness all work on the same repository. Each one starts
from zero: the team's standards are copied into separate rules files that drift, and a decision one
agent made last month is invisible to the next. Rules files are also advisory. Nothing checks them.

Cairn gives the team one memory in a Meko datapack, hands each agent the part of it that binds the
files it is about to touch, and then **checks the change against that same memory** before it lands.

```
    standards + ADRs + incidents            Meko datapack
    (rules/*.md in git)              ->     memories + knowledge base + traces
                                                   |
                    +------------------------------+------------------------------+
                    |                              |                              |
             cairn brief                    cairn check                    cairn sync
        (before the agent works)       (before the change lands)      (when a rule changes)
```

## Why this is not just RAG over a wiki

1. **Rules carry their own enforcement data.** Each rule is stored as a memory with a header naming
   the file globs it governs and, where it can be mechanical, a pattern the change must not contain.
   The same record is what the agent reads and what the gate applies.
2. **The gate has two layers.** Deterministic checks run with no model and no cost. A model judges
   the rules that need reading, and says *which line satisfies the rule* when it passes. With no
   model configured those rules are reported `unchecked`, never guessed.
3. **A citation contract.** An agent must end its work with `Cairn-Used: STD-003, ADR-001`. A must-rule
   that binds the change but is not named fails the change, so silence is not compliance.
4. **Supersede discipline.** A new decision that declares `supersedes: ADR-001` fails unless the old
   ADR is marked `status: superseded` in the same change. Memory that cannot be replaced rots.
5. **Every verdict is a Meko trace.** The gate writes its verdict into the datapack as a conversation
   turn, so "why did the agent do that?" is answered in the Meko portal, next to the memories the
   agent actually retrieved.

## Quick start

Requirements: Python 3.10+, a Meko endpoint (local or Cloud).

```bash
# 1. Meko, running locally (open source, Apache-2.0)
curl -fsSL https://mekodata.ai/install.sh | sh
meko start                      # MCP at http://127.0.0.1:7777/mcp
export MEKO_TOKEN=$(meko token)

# ...or Meko Cloud instead
export MEKO_MCP_URL=https://mcp.mekodata.ai/mcp
export MEKO_TOKEN=mko_tkn_...   # Settings -> API Keys at cloud.mekodata.ai

# 2. Cairn
git clone <this repo> && cd cairn
python3 -m cairn --root demo/project init --datapack cairn-orders --rules demo/project/rules
python3 -m cairn --root demo/project brief --task "add a split refund endpoint" \
    --files app/handlers/split_refund.py
python3 -m cairn --root demo/project check --task "add a split refund endpoint" \
    --diff demo/project/patches/naive.diff
```

The `check` above exits non-zero and prints the violations. The memory-aware patch passes:

```bash
python3 -m cairn --root demo/project check --task "add a split refund endpoint" \
    --diff demo/project/patches/aware.diff \
    --citations STD-001,STD-002,STD-003,STD-004,ADR-001,INC-2026-12-02
```

### Connecting a real coding agent

Every agent that can speak MCP points at the same Meko endpoint, with its own `agent_id`:

```bash
meko agent connect claude    # or codex, cursor, opencode, kiro
```

Then the agent gets the brief and the verdict through the same tools Cairn uses. Cairn never needs
the agent's vendor: it needs the agent to read the brief before it works and to name the rules it
followed when it finishes.

Cairn also ships its own MCP server, so an agent can call Cairn as a tool instead of a shell command:

```bash
claude mcp add cairn -- python3 -m cairn mcp --root /path/to/project
```

```json
{"mcpServers": {"cairn": {"command": "python3", "args": ["-m", "cairn", "mcp", "--root", "/path/to/project"]}}}
```

It exposes `cairn_brief`, `cairn_check`, `cairn_remember` and `cairn_rules` over stdio. Two different
agents, one Meko datapack, the same rules.

### Model layer (optional)

The deterministic layer needs no model. For the semantic layer and the reference harness:

```bash
export CLOUDFLARE_ACCOUNT_ID=...        # Workers AI, free daily allowance, no card
export CLOUDFLARE_API_TOKEN=...
# or OPENAI_API_KEY=... / ANTHROPIC_API_KEY=...
```

Defaults: `@cf/qwen/qwen2.5-coder-32b-instruct` for the coder agent,
`@cf/meta/llama-3.3-70b-instruct-fp8-fast` for the judge. Override with `CAIRN_CODER_MODEL`,
`CAIRN_JUDGE_MODEL`, or `CAIRN_LLM=none` to turn the semantic layer off.

## Commands

| command | what it does |
| --- | --- |
| `cairn init --datapack NAME --rules DIR` | create the datapack, seed rules as memories, upload rule docs to the knowledge base |
| `cairn sync --rules DIR` | update changed rules in place, add new ones (this is how memory evolves) |
| `cairn brief --task ... --files ...` | one `context_search` plus the path-bound rules, as the agent's brief |
| `cairn check --diff ... --citations ...` | the gate: deterministic checks, model judgement, citation contract, supersede check |
| `cairn remember --id ... --text ...` | store a decision or an incident learned mid-session |
| `cairn promote --ids ...` | promote private memories into collective memory (Meko's own lifecycle) |
| `cairn metrics` | datapack context size, searches, relevance, tokens saved, from `datapack_metrics` |
| `cairn status` | connection status |

## Benchmark

`python -m bench.run --recorded` judges recorded agent output, so a judge can reproduce the numbers
with no API key. `python -m bench.run --live` runs the same four tasks through the reference harness
against a real model, with up to two rework rounds, feeding each failure back to the agent.

Results are written to `bench/results_recorded.md` and `bench/results_live.md`.

## Layout

```
cairn/            the package: mcp client, store, rules, brief, gate, llm adapter, cli
demo/project/     a small orders service with rules, an incident, and recorded patches
agents/harness.py the reference coding agent (with and without memory)
bench/            task suite and the benchmark runner
docs/             architecture, Meko usage map, benchmark method
```

## Honest limits

- The recorded benchmark is a replay of agent output kept in the repo. It measures the gate, not the
  model. The live mode measures the model, and its numbers are the ones to trust.
- Deterministic checks only fire for rules that declare a pattern. Everything else needs the model,
  and a small model sometimes misjudges a rule; the report says which layer produced each verdict.
- Cairn stores memory in Meko and rules in git. The repo stays the source of truth for what a rule
  says; Meko is what makes it shared, searchable and traceable.

## Licence

MIT. Built on Meko, which is Apache-2.0.
