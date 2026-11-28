# Restaurant Kitchen

Restaurant Kitchen is a planned multi-agent simulation for a dinner service. A
Head Chef coordinates four specialists to fulfill customer orders using a fixed
pantry, recipe catalog, equipment inventory, and service deadlines.

## Repository layout

| Path | Purpose |
| --- | --- |
| `kitchen/head_chef.py` | Coordinate the specialists, route feedback, and return the service plan. |
| `kitchen/schemas.py` | Define kitchen inputs, agent messages, and the final plan. |
| `kitchen/validator.py` | Check stock, dietary constraints, equipment, and timing. |
| `kitchen/agents/pantry_and_recipes/` | Pantry Chef and Recipe Developer modules. |
| `kitchen/agents/cook_and_expedite/` | Line Cook and Expeditor modules. |
| `data/` | Recipe catalog, development scenarios, held-out scenarios, and answer key. |
| `baselines/` | Single-agent API baseline and the ChatGPT prompt. |
| `evaluation/` | Experiment runner and shared scoring. |
| `results/` | Run logs, scores, and report figures. |

## Planned workflow

1. The Pantry Chef checks inventory and surfaces possible substitutions.
2. The Recipe Developer chooses and adapts catalog recipes.
3. The Line Cook schedules recipe steps around equipment and deadlines.
4. The Expeditor reviews the proposed service against the original orders.
5. The Head Chef routes any flagged issues through one repair round and returns
   the plan, including reasons for any unserved orders.

The first shared implementation task is defining the input and output schemas.
The baseline systems will use the same scenario inputs and final plan format.
The evaluation will use the held-out scenarios and their answer key to measure
validity, order fulfillment, and efficiency.
