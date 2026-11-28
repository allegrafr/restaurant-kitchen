"""Validate proposed service plans using only the scenario and recipe catalog."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from .schemas import UNSERVED_REASONS, JsonObject


@dataclass(frozen=True)
class Issue:
    code: str
    stage: str
    message: str
    order_ids: tuple[str, ...] = ()


@dataclass
class ServedOrder:
    order_id: str
    ingredients: dict[str, int]
    # Each slot contains equipment, start minute, and end minute.
    slots: list[tuple[str, int, int]] = field(default_factory=list)


@dataclass
class Validation:
    issues: list[Issue]
    valid_served_ids: tuple[str, ...]
    unserved_reasons: dict[str, str]


def recipe_quantities(recipe: JsonObject, servings: int,
                      substitutions: dict[str, str]) -> dict[str, int]:
    quantities: Counter[str] = Counter()
    for ingredient, quantity in recipe["ingredients"].items():
        quantities[substitutions.get(ingredient, ingredient)] += quantity * servings
    return dict(quantities)


def _ingredients(entry: JsonObject, order: JsonObject, catalog: JsonObject,
                 issues: list[Issue]) -> dict[str, int]:
    order_ids = (order["id"],)
    recipe = catalog["recipes"][order["dish"]]
    if entry.get("recipe_id") != order["dish"]:
        issues.append(Issue("recipe", "recipe", "Expected the requested catalog recipe.", order_ids))

    substitutions = entry.get("substitutions")
    if not isinstance(substitutions, dict) or any(
        replacement not in recipe.get("substitutions", {}).get(ingredient, [])
        for ingredient, replacement in substitutions.items()
    ):
        issues.append(Issue("substitution", "recipe", "Use only approved substitutions.", order_ids))
        return {}

    expected = recipe_quantities(recipe, order["servings"], substitutions)
    actual = entry.get("ingredients")
    if (not isinstance(actual, dict) or actual != expected
            or any(type(quantity) is not int for quantity in actual.values())):
        issues.append(Issue("quantity", "recipe", f"Expected ingredient quantities {expected}.",
                            order_ids))

    avoid = set(order["avoid"])
    restricted = sorted(
        ingredient for ingredient in expected
        if avoid.intersection(catalog["ingredients"][ingredient]["tags"])
    )
    if restricted:
        issues.append(Issue("dietary", "recipe", f"Restricted ingredients: {', '.join(restricted)}.",
                            order_ids))
    return expected


def _schedule(entry: JsonObject, order: JsonObject, catalog: JsonObject,
              issues: list[Issue]) -> list[tuple[str, int, int]]:
    order_ids = (order["id"],)
    recipe_steps = catalog["recipes"][order["dish"]]["steps"]
    raw_steps = entry.get("steps")
    if not isinstance(raw_steps, list):
        issues.append(Issue("steps", "cook", "Expected a scheduled steps array.", order_ids))
        return []

    starts = {}
    for step in raw_steps:
        if (not isinstance(step, dict) or not isinstance(step.get("step_id"), str)
                or type(step.get("start")) is not int or step["start"] < 0
                or step["step_id"] in starts):
            issues.append(Issue("steps", "cook",
                                "Use unique catalog step IDs and nonnegative integer start times.",
                                order_ids))
            return []
        starts[step["step_id"]] = step["start"]
    if starts.keys() != {step["id"] for step in recipe_steps}:
        issues.append(Issue("steps", "cook", "Schedule every catalog step exactly once.", order_ids))
        return []

    slots = []
    previous_end = 0
    for step in recipe_steps:
        start = starts[step["id"]]
        end = start + step["minutes"]
        if start < previous_end:
            issues.append(Issue("precedence", "cook", f"Step {step['id']} starts too early.",
                                order_ids))
        slots.append((step["equipment"], start, end))
        previous_end = end
    if max(end for _, _, end in slots) > order["deadline"]:
        issues.append(Issue("deadline", "cook", f"Order finishes after minute {order['deadline']}.",
                            order_ids))
    return slots


def _shared_issues(scenario: JsonObject, served: tuple[ServedOrder, ...]) -> list[Issue]:
    issues = []
    used: Counter[str] = Counter()
    for order in served:
        used.update(order.ingredients)
    for ingredient, quantity in sorted(used.items()):
        stock = scenario["stock"].get(ingredient, 0)
        if quantity > stock:
            users = tuple(order.order_id for order in served if ingredient in order.ingredients)
            issues.append(Issue("stock", "recipe", f"{ingredient}: used {quantity}, have {stock}.",
                                users))

    slots = defaultdict(list)
    for order in served:
        for equipment, start, end in order.slots:
            slots[equipment].append((start, end, order.order_id))
    for equipment, bookings in sorted(slots.items()):
        capacity = scenario["equipment"].get(equipment, 0)
        for start in sorted({start for start, _, _ in bookings}):
            active = sorted(order_id for begin, end, order_id in bookings if begin <= start < end)
            if len(active) > capacity:
                issues.append(Issue("equipment", "cook",
                                    f"{equipment} exceeds capacity {capacity} at minute {start}.",
                                    tuple(dict.fromkeys(active))))
                break
    return issues


def validate(scenario: JsonObject, catalog: JsonObject, plan: JsonObject) -> Validation:
    """Check completeness, orders, and shared capacity, then count feasible submitted orders."""
    orders = {order["id"]: order for order in scenario["orders"]}
    entries = plan.get("orders")
    if not isinstance(entries, list):
        return Validation([Issue("format", "cook", "Expected an orders array.")], (), {})

    issues = []
    served = []
    individually_valid = []
    unserved = {}
    counts = Counter(
        entry["order_id"] for entry in entries
        if isinstance(entry, dict) and isinstance(entry.get("order_id"), str)
    )
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("order_id"), str):
            issues.append(Issue("format", "cook", "Each order entry must include an order ID."))
            continue
        order_id = entry["order_id"]
        if order_id not in orders:
            issues.append(Issue("unknown_order", "cook", "Unknown order ID.", (order_id,)))
            continue
        if counts[order_id] != 1:
            continue
        order = orders[order_id]
        if entry.get("status") == "served":
            order_issues: list[Issue] = []
            ingredients = _ingredients(entry, order, catalog, order_issues)
            slots = _schedule(entry, order, catalog, order_issues)
            served_order = ServedOrder(order_id, ingredients, slots)
            served.append(served_order)
            if not order_issues:
                individually_valid.append(served_order)
            issues.extend(order_issues)
        elif entry.get("status") == "unserved" and entry.get("reason") in UNSERVED_REASONS:
            unserved[order_id] = entry["reason"]
        else:
            issues.append(Issue("status", "cook", "Use served or unserved with a reason code.",
                                (order_id,)))

    for order_id in orders:
        if counts[order_id] == 0:
            issues.append(Issue("missing_order", "cook", "Order missing from plan.", (order_id,)))
        elif counts[order_id] > 1:
            issues.append(Issue("duplicate_order", "cook", "Order appears more than once.",
                                (order_id,)))
    issues.extend(_shared_issues(scenario, tuple(served)))
    for size in range(len(individually_valid), 0, -1):
        for subset in combinations(individually_valid, size):
            if not _shared_issues(scenario, subset):
                return Validation(issues, tuple(sorted(order.order_id for order in subset)), unserved)
    return Validation(issues, (), unserved)


def plan_rank(report: Validation) -> tuple[bool, int, int]:
    """Prefer valid plans, then more jointly valid orders, then fewer issues."""
    return (not report.issues, len(report.valid_served_ids), -len(report.issues))
