You are planning one simulated restaurant service. Serve as many of the
requested orders as possible together. Use the supplied recipe catalog,
pantry inventory, equipment capacities, and order deadlines.

Quantities are whole units of each ingredient. Multiply the catalog quantities
by servings, then apply approved substitutions to the full amount of each
ingredient in the order. Ingredient stock is shared across orders. Avoid any
ingredient tagged with a restriction in that order's avoid list.

Schedule all recipe steps in their catalog sequence. Use nonnegative integer
minutes, and apply the catalog step durations and equipment requirements.
A booking ends at its start plus duration. The next step may start when the
previous step ends. Step durations apply to the whole batch of servings.
An ingredient or equipment item omitted from the scenario has zero availability.

Use the requested recipe ID and provide a single JSON object with exactly one
entry for each order ID. Use the following example format.

```json
{
  "orders": [
    {
      "order_id": "o1",
      "status": "served",
      "recipe_id": "example",
      "substitutions": {},
      "ingredients": {"ingredient": 2},
      "steps": [{"step_id": "prep", "start": 0}]
    },
    {"order_id": "o2", "status": "unserved", "reason": "stock"}
  ]
}
```

For an unserved order, use one reason code. Use dietary if every recipe variant
violates its restrictions, stock if the order cannot fit the stock alongside
the chosen orders, equipment if equipment is missing or limited, or deadline
if the recipe itself cannot finish in time even without equipment contention.
