"""Plan the full service with one generalist API agent."""

from dataclasses import asdict

from kitchen.model import ModelClient
from kitchen.schemas import PLAN_FORMAT, JsonObject, PlanRun
from kitchen.validator import plan_rank, validate

INSTRUCTION = """You are planning one simulated restaurant service. Serve as
many orders as possible together. Respect the shared pantry and equipment
capacity, all dietary restrictions, catalog step durations and sequence, and
each order's deadline. Use only catalog recipes and approved substitutions.
Scale quantities by servings and replace the full quantity of an ingredient
when substituting. Step durations apply to the whole order. Missing inventory
or equipment capacity is zero. Equipment bookings end at start plus duration.
The next step may start when the prior step ends. Use integer minutes from time zero.

""" + PLAN_FORMAT

REVIEW_INSTRUCTION = INSTRUCTION + """

Review your service plan against the original
orders and the supplied validator issues. Look for any uncaught issue,
including feasible orders you could add or unjustified unserved reasons.
Return the full revised plan. If the original plan is good, return it.
"""


def run(client: ModelClient, scenario: JsonObject, catalog: JsonObject) -> PlanRun:
    inputs = {"scenario": scenario, "catalog": catalog}
    initial = client.complete(INSTRUCTION, inputs)
    initial_report = validate(scenario, catalog, initial)
    issues = [asdict(issue) for issue in initial_report.issues]
    revised = client.complete(
        REVIEW_INSTRUCTION,
        {**inputs, "previous_plan": initial, "validation_issues": issues},
    )
    revised_report = validate(scenario, catalog, revised)
    final = revised if plan_rank(revised_report) >= plan_rank(initial_report) else initial
    return PlanRun(initial, final, [
        {"stage": "generalist", "round": 0, "output": initial},
        {"stage": "generalist", "round": 1, "issues": issues, "output": revised,
         "accepted_revision": final is revised},
    ])
