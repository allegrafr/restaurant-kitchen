"""Identify suitable ingredients and shared stock conflicts."""

from ...model import ModelClient
from ...schemas import JsonObject

INSTRUCTION = """You are the Pantry Chef for one simulated restaurant service.
Read the pantry, the recipes requested, and the dietary tags. For each order,
compare the scaled ingredient requirements against actual stock and identify
approved substitutions. Quantities are shared across the whole batch. Point out
orders competing for the same stock and alternatives that free scarce items.
Flag dietary or stock blockers and distinguish them from solvable conflicts.
Return {"orders":[{"order_id":"...","options":[{"substitutions":{},
"ingredients":{}}],"blockers":[]}],"shared_stock_conflicts":[]}.
This is a feasibility assessment. Leave final batch allocation to the Recipe Developer.
If repair feedback is present, address it explicitly."""


def run(client: ModelClient, scenario: JsonObject, catalog: JsonObject, *,
        feedback: list[JsonObject]) -> JsonObject:
    return client.complete(
        INSTRUCTION, {"scenario": scenario, "catalog": catalog, "feedback": feedback}
    )
