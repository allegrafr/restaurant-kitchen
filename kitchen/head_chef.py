"""Coordinate the specialist agents and route one round of repairs."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from importlib import import_module

from .agents.pantry_and_recipes import pantry_chef, recipe_developer
from .model import ModelClient, ModelOutputError
from .schemas import JsonObject, PlanRun
from .validator import plan_rank, validate

STAGES = ("pantry", "recipe", "cook")
Stage = Callable[..., JsonObject]
ROUTING_INSTRUCTION = """You are the Head Chef. Decide where one repair round
should begin. The selected stage and all downstream stages will rerun. Choose
pantry for a mistaken inventory or substitution assessment, recipe for a
dietary or allocation change, and cook for a scheduling or plan-format fix.
Consider the earliest cause when several issues are related. Respond with
{"stage":"pantry"} or the corresponding recipe or cook stage."""


class IntegrationError(RuntimeError):
    """A teammate's agent module is present but its entry point is unavailable."""


def _load_agent(name: str) -> Stage:
    module = import_module(f".agents.cook_and_expedite.{name}", __package__)
    run = getattr(module, "run", None)
    if not callable(run):
        raise IntegrationError(f"{name}.run is not implemented. See the teammate interface in README.md.")
    return run


def _review_issues(review: JsonObject) -> list[JsonObject]:
    issues = review.get("issues")
    if not isinstance(issues, list) or any(
        not isinstance(issue, dict)
        or issue.get("stage") not in STAGES
        or not isinstance(issue.get("message"), str)
        or not issue["message"].strip()
        for issue in issues
    ):
        raise ModelOutputError("Expeditor must return an issues array with a stage and message per issue.")
    return issues


@dataclass
class HeadChef:
    cook: Stage
    expeditor: Stage

    @classmethod
    def with_teammate_agents(cls) -> "HeadChef":
        return cls(_load_agent("line_cook"), _load_agent("expeditor"))

    def run(self, client: ModelClient, scenario: JsonObject, catalog: JsonObject) -> PlanRun:
        trace: list[JsonObject] = []
        pantry = pantry_chef.run(client, scenario, catalog, feedback=[])
        trace.append({"stage": "pantry", "round": 0, "output": pantry})
        draft = recipe_developer.run(client, scenario, catalog, pantry, feedback=[])
        trace.append({"stage": "recipe", "round": 0, "output": draft})
        initial = self.cook(client, scenario, catalog, draft, feedback=[])
        trace.append({"stage": "cook", "round": 0, "output": initial})
        initial_report = validate(scenario, catalog, initial)
        errors = [asdict(issue) for issue in initial_report.issues]
        review = self.expeditor(client, scenario, catalog, initial, validation_issues=errors)
        trace.append({"stage": "expeditor", "round": 0, "output": review})
        feedback = errors + _review_issues(review)
        if not feedback:
            return PlanRun(initial, initial, trace)

        route = client.complete(
            ROUTING_INSTRUCTION, {"scenario": scenario, "plan": initial, "issues": feedback}
        ).get("stage")
        # Restart early enough to address every reported issue.
        required_stage = min(STAGES.index(issue["stage"]) for issue in feedback)
        selected = min(required_stage, STAGES.index(route)) if route in STAGES else required_stage
        trace.append({"stage": "head_chef", "round": 1,
                      "restart_at": STAGES[selected], "issues": feedback})

        if selected == 0:
            pantry = pantry_chef.run(client, scenario, catalog, feedback=feedback)
            trace.append({"stage": "pantry", "round": 1, "output": pantry})
        if selected <= 1:
            draft = recipe_developer.run(client, scenario, catalog, pantry, feedback=feedback)
            trace.append({"stage": "recipe", "round": 1, "output": draft})
        revised = self.cook(client, scenario, catalog, draft, feedback=feedback)
        trace.append({"stage": "cook", "round": 1, "output": revised})
        revised_report = validate(scenario, catalog, revised)
        revised_review = self.expeditor(
            client, scenario, catalog, revised,
            validation_issues=[asdict(issue) for issue in revised_report.issues],
        )
        trace.append({"stage": "expeditor", "round": 1, "output": revised_review})

        initial_rank = (plan_rank(initial_report), -len(review["issues"]))
        revised_rank = (plan_rank(revised_report), -len(_review_issues(revised_review)))
        final = revised if revised_rank >= initial_rank else initial
        trace.append({"stage": "head_chef", "round": 1, "accepted_revision": final is revised})
        return PlanRun(initial, final, trace)
