# Presentation outline and demo script

Ten slides. The video script below runs to about 4:20, inside the 5-minute limit.

## Slides

1. **Title.** Cairn: project memory that every coding agent shares, and the gate enforces it.
   ContextCon, theme "One Memory, Every Coding Agent". Built on Meko.
2. **The problem, in one picture.** Three agents, three rules files, one repo. Claude Code reads
   `CLAUDE.md`, Cursor reads `.cursorrules`, a background Codex run reads neither. The same standard
   is written three times and drifts. A decision made in one session is invisible to the next.
3. **Why rules files fail.** They are suggestions. Nothing fails when a change breaks one. Retrieval
   without enforcement is a suggestion with extra steps.
4. **What Cairn does.** One Meko datapack per project. Rules live in git as reviewable files, and in
   Meko as memories that carry their own enforcement data. An agent asks for a brief before it works;
   the gate checks the change against the same memory before it lands.
5. **The gate, in four layers.** Deterministic pattern checks (no model, no cost). Model judgement
   for the rules that need reading, which names the line that satisfies the rule when it passes. A
   citation contract: a binding must-rule the agent did not name fails the change. Supersede
   discipline: a new decision must mark the old one superseded in the same change.
6. **The trace.** One Meko conversation per run: the task, the memories retrieved, the change, the
   verdict. "Why did the agent do that" is answered next to the memory it used.
7. **Evidence.** Table from `bench/results_live.md`: violations on the first attempt, rounds needed,
   tokens spent, with and without memory. Plus `cairn metrics`: datapack size in tokens, searches,
   relevance, tokens saved by `context_search`.
8. **Two findings from building it.** (a) The agent without memory dodged every path-scoped rule by
   putting the handler in the wrong directory; memory has to cover structure, so we added a layout
   rule and the gate caught it. (b) A vaguely worded rule gets over-applied by the judge; tightening
   the rule text fixed it. Rules are code.
9. **The learning loop.** A lesson learned in one session is a private memory, then a Meko learning,
   then promoted into collective memory, and the next agent follows it without any change to its
   setup. `memory_promote` is the human decision point, not an automatic one.
10. **What is next.** GitHub PR check, one datapack per team rather than per repo, and a reviewer
    agent that proposes the supersede instead of only blocking.

## Video script (about 4:20)

**0:00-0:25 - the problem.** Screen: three rules files in one repo, side by side, disagreeing.
Voice: "Three agents work on this repo. Each one starts from zero. The standards are copied into
three files that already disagree, and nothing checks any of them."

**0:25-0:55 - the brief.** Terminal: `cairn brief --task "add a split refund endpoint"`. The brief
prints six binding rules and one knowledge-base passage, ending with the line Meko reported: this
brief cost 1,000 tokens, 3,800 fewer than sending the datapack. Voice: "One Meko call. The agent gets
the rules that bind these files, and the incident that cost the team a day last month."

**0:55-1:35 - the gate catches a naive change.** Terminal: `cairn check --diff naive.diff`. Six
violations print, each with a line: float rounding, raw SQL in a handler, a bare ValueError, no
idempotency key. Voice: "Deterministic checks catch three without a model. The judge catches the
other three, and names the line."

**1:35-2:15 - the memory-aware change passes, and says why.** Terminal: same command with the
aware patch and its citations. Voice: "This one passes, and the judge tells the reviewer which line
satisfies each rule: split_cents on line 15, the repo layer on lines 8 and 9."

**2:15-3:00 - the trace in Meko.** Browser: the Meko portal, the datapack, the conversation, the
memories retrieved. Voice: "Every memory operation and every verdict is a Meko trace. This is the
answer to 'why did the agent do that', sitting next to the memory it used."

**3:00-3:40 - two agents, one memory.** Screen: Claude Code connected with `meko agent connect`, then
the reference harness, both calling `cairn brief` against the same datapack. Voice: "Different tools,
same memory. A decision one agent records is in the other's next brief, with no configuration."

**3:40-4:20 - the numbers and the loop.** Screen: the benchmark table, then `cairn promote`.
Voice: "Without memory, seven violations on the first attempt and a rework round. With it, zero and
one round, and fewer tokens overall. And when an agent learns something new, a human promotes it into
collective memory, and every agent follows it from then on."
