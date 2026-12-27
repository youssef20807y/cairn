# Cairn benchmark

Mode: recorded agent output. Judge: the gate (deterministic checks plus the model layer when available).

| task | without memory | with memory | violations, first round (without / with) | rounds (without / with) | tokens without | tokens with |
| --- | --- | --- | --- | --- | --- | --- |
| split-refund | fail | pass | 6 / 0 | 2 / 1 | 0 | 0 |
| order-timeline | fail | fail | 4 / 1 | 2 / 2 | 0 | 0 |
| cancel-order | fail | fail | 5 / 1 | 2 / 2 | 0 | 0 |
| refund-export | fail | fail | 4 / 1 | 2 / 2 | 0 | 0 |
| **total** | 0/4 pass | 1/4 pass | **19 / 3** | **8 / 7** | 0 | 0 |

A run without memory is the same agent, same model, same task, with the brief removed.
A violation is a rule in project memory that the change breaks, or a must-rule the agent
did not cite. Tokens are what the agent spent on model calls across all rounds.
