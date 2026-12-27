# How Cairn uses Meko

Meko is the context layer, not a cache. Every Meko capability below is load-bearing.

| Meko capability | Where Cairn uses it | Why it matters here |
| --- | --- | --- |
| **Datapack** | one per project (`cairn-orders` in the demo) | the unit of team memory; every agent connects to the same one |
| **Memories** (`memory_add`) | each rule, decision and incident, with an inline self-describing header | the record the agent reads and the gate enforces are the same record |
| **`memory_get_all`** | every binding rule for a change, paged | scope, not similarity, decides whether a rule binds a file |
| **`memory_search`** | ranked candidates when the gate needs breadth | catches incidents and decisions whose scope is not a path |
| **`memory_update`** | `cairn sync` updates a rule in place | a rule that changes keeps its identity instead of duplicating |
| **Knowledge base** (`knowledgebase_upload_file` / `_document`) | the rule documents themselves | `knowledgebase_search` returns the passage, with the surrounding reasoning the memory header cannot hold |
| **`context_search`** | one call per brief, across memory, knowledge base and past conversations | the brief is one lookup, and Meko reports what it saved |
| **Token accounting** | `context_search.token_savings`, `datapack_metrics` | the brief's cost is measured by the platform, not estimated by us |
| **Conversations** (`conversation_create` / `_add_message`) | one conversation per run, plus one turn per gate verdict | the audit trail: task, retrieval, change, verdict in one place |
| **Traces / portal** | every memory operation and model call is attributed to the calling agent | "why did the agent do that" is answered next to the memory it used |
| **Collective memory / promotion** (`memory_promote`) | `cairn promote` moves a session's lesson into shared knowledge | the loop from one agent's private lesson to every agent following it |
| **`agent_id`** | `cairn:coder`, `cairn:reviewer`, `claude_code:repo`, ... | attribution without filtering: every agent writes to the same memory |

## The learning loop, end to end

1. An agent hits something new mid-task and calls `cairn remember` — a private memory in the datapack.
2. Meko surfaces it as a learning next to the knowledge base it resembles.
3. A human promotes it (`cairn promote`), which writes collective memory and shared knowledge.
4. Every other agent's next `cairn brief` returns it, with no change to their setup.
5. If it later contradicts an existing decision, the gate demands an explicit supersede.

## What the judges can check

- The datapack in the portal: memories, knowledge base, conversations, traces.
- `cairn metrics`: context size, searches, relevance band, tokens saved.
- The benchmark: `bench/results_recorded.md` (reproducible) and `bench/results_live.md` (real model).
