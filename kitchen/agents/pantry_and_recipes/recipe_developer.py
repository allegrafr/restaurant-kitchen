"""Allocate recipe variants across the order batch."""

from ...model import ModelClient
from ...schemas import JsonObject

INSTRUCTION = """You are the Recipe Developer for one simulated restaurant service.
Use the Pantry Chef's assessment and the original scenario to allocate approved
recipe variants across the batch. Maximize the number of orders that can be
served. Stay within shared stock and dietary restrictions. Each requested dish
must keep its catalog recipe ID, with only the approved substitutions.
Consider deadlines and bottlenecks when choosing which orders to prioritize.
Multiply ingredient quantities by servings and aggregate replacement quantities.
Return {"orders":[{"order_id":"o1","status":"proposed","recipe_id":"...",
"substitutions":{},"ingredients":{}},{"order_id":"o2","status":"unserved",
"reason":"stock"}]}. Account for every order. Unserved reason codes are stock,
dietary, equipment, and deadline. The Line Cook will schedule the steps.
Use repair feedback to reconsider affected allocations or order priorities."""


def run(client: ModelClient, scenario: JsonObject, catalog: JsonObject,
        pantry_report: JsonObject, *, feedback: list[JsonObject]) -> JsonObject:
    return client.complete(
        INSTRUCTION,
        {"scenario": scenario, "catalog": catalog, "pantry_report": pantry_report,
         "feedback": feedback},
    )
