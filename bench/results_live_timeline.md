# Cairn benchmark

Mode: live agents. Judge: the gate (deterministic checks plus the model layer when available).

| task | without memory | with memory | violations, first round (without / with) | rounds (without / with) | tokens without | tokens with |
| --- | --- | --- | --- | --- | --- | --- |
| order-timeline | fail | fail | 1 / 1 | 2 / 2 | 2364 | 4688 |
| **total** | 0/1 pass | 0/1 pass | **1 / 1** | **2 / 2** | 2364 | 4688 |

A run without memory is the same agent, same model, same task, with the brief removed.
A violation is a rule in project memory that the change breaks, or a must-rule the agent
did not cite. Tokens are what the agent spent on model calls across all rounds.
