# Cairn benchmark

Mode: recorded agent output. Judge: the gate (deterministic checks plus the model layer when available).

| task | without memory | with memory | violations, first round (without / with) | rounds (without / with) | tokens without | tokens with |
| --- | --- | --- | --- | --- | --- | --- |
| split-refund | fail | pass | 6 / 0 | 2 / 1 | 0 | 0 |
| order-timeline | fail | pass | 4 / 0 | 2 / 1 | 0 | 0 |
| cancel-order | fail | pass | 5 / 0 | 2 / 1 | 0 | 0 |
| refund-export | fail | pass | 4 / 0 | 2 / 1 | 0 | 0 |
| **total** | 0/4 pass | 4/4 pass | **19 / 0** | **8 / 4** | 0 | 0 |

A run without memory is the same agent, same model, same task, with the brief removed.
A violation is a rule in project memory that the change breaks, or a must-rule the agent
did not cite. Tokens are what the agent spent on model calls across all rounds.
