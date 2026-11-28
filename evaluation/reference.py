"""Generate and verify the offline answer key for the small evaluation dataset."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations, product

from kitchen.schemas import DATA_DIR, JsonObject, read_json, read_jsonl
from kitchen.validator import recipe_quantities, validate


def _variants(order: JsonObject, catalog: JsonObject) -> list[JsonObject]:
    recipe = catalog["recipes"][order["dish"]]
    alternatives = recipe.get("substitutions", {})
    options = []
    for choices in product(*([ingredient, *replacements]
                             for ingredient, replacements in alternatives.items())):
        substitutions = {
            original: replacement for original, replacement in zip(alternatives, choices)
            if original != replacement
        }
        quantities = recipe_quantities(recipe, order["servings"], substitutions)
        if any(set(order["avoid"]).intersection(catalog["ingredients"][item]["tags"])
               for item in quantities):
            continue
        options.append({
            "order_id": order["id"], "status": "served", "recipe_id": order["dish"],
            "substitutions": substitutions, "ingredients": quantities,
        })
    return options


def _allocate(choices: list[list[JsonObject]], stock: dict[str, int]) -> tuple[JsonObject, ...] | None:
    for candidate in product(*choices):
        total: Counter[str] = Counter()
        for entry in candidate:
            total.update(entry["ingredients"])
        if all(quantity <= stock.get(item, 0) for item, quantity in total.items()):
            return candidate
    return None


def _schedule(orders: tuple[JsonObject, ...], catalog: JsonObject,
              capacity: dict[str, int]) -> dict[str, list[JsonObject]] | None:
    steps = [catalog["recipes"][order["dish"]]["steps"] for order in orders]
    if any(capacity.get(step["equipment"], 0) < 1 for chain in steps for step in chain):
        return None
    occupied: dict[str, Counter[int]] = defaultdict(Counter)
    starts: list[list[JsonObject]] = [[] for _ in orders]
    ends = [0] * len(orders)

    def place_next(last_start: int) -> bool:
        if all(len(booked) == len(chain) for booked, chain in zip(starts, steps)):
            return True
        for index, chain in enumerate(steps):
            position = len(starts[index])
            if position == len(chain):
                continue
            step = chain[position]
            duration = step["minutes"]
            equipment = step["equipment"]
            previous_end = ends[index]
            earliest = max(last_start, previous_end)
            latest = orders[index]["deadline"] - sum(part["minutes"] for part in chain[position:])
            for start in range(earliest, latest + 1):
                minutes = range(start, start + duration)
                if any(occupied[equipment][minute] >= capacity[equipment] for minute in minutes):
                    continue
                occupied[equipment].update(minutes)
                starts[index].append({"step_id": step["id"], "start": start})
                ends[index] = start + duration
                if place_next(start):
                    return True
                occupied[equipment].subtract(minutes)
                starts[index].pop()
                ends[index] = previous_end
                # Enumerate step orderings. For a fixed ordering, an earlier
                # feasible start cannot delay a later step in that ordering.
                break
        return False

    if place_next(0):
        return {order["id"]: scheduled for order, scheduled in zip(orders, starts)}
    return None


def answer_for(scenario: JsonObject, catalog: JsonObject) -> JsonObject:
    """Enumerate every maximal served set and produce a concrete witness plan."""
    orders = sorted(scenario["orders"], key=lambda order: order["id"])
    options = {order["id"]: _variants(order, catalog) for order in orders}

    def allocation(batch: tuple[JsonObject, ...]) -> tuple[JsonObject, ...] | None:
        return _allocate([options[order["id"]] for order in batch], scenario["stock"])

    def reason_for(order: JsonObject, batch: tuple[JsonObject, ...]) -> str:
        if not options[order["id"]]:
            return "dietary"
        if allocation((*batch, order)) is None:
            return "stock"
        chain = catalog["recipes"][order["dish"]]["steps"]
        if any(not scenario["equipment"].get(step["equipment"], 0) for step in chain):
            return "equipment"
        if sum(step["minutes"] for step in chain) > order["deadline"]:
            return "deadline"
        return "equipment"

    for size in range(len(orders), -1, -1):
        outcomes = []
        witness = None
        for batch in combinations(orders, size):
            chosen = allocation(batch)
            if chosen is None:
                continue
            schedule = _schedule(batch, catalog, scenario["equipment"])
            if schedule is None:
                continue
            unserved = {
                order["id"]: reason_for(order, batch)
                for order in orders if order["id"] not in schedule
            }
            outcomes.append({"served_ids": sorted(schedule), "unserved_reasons": unserved})
            if witness is None:
                witness = {"orders": [
                    *({**entry, "steps": schedule[entry["order_id"]]} for entry in chosen),
                    *({"order_id": order_id, "status": "unserved", "reason": reason}
                      for order_id, reason in unserved.items()),
                ]}
        if witness is not None:
            report = validate(scenario, catalog, witness)
            if report.issues or len(report.valid_served_ids) != size:
                raise ValueError(f"Invalid reference plan for {scenario['id']}: {report.issues}")
            return {"max_served": size, "outcomes": outcomes, "witness": witness}
    raise RuntimeError("The empty served set must be feasible.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Confirm the saved key matches.")
    args = parser.parse_args()
    catalog = read_json(DATA_DIR / "recipes.json")
    scenarios = read_jsonl(DATA_DIR / "test.jsonl")
    answers = {scenario["id"]: answer_for(scenario, catalog) for scenario in scenarios}
    path = DATA_DIR / "test_answer_key.json"
    if args.check:
        if read_json(path) != answers:
            parser.error("The saved answer key does not match the computed key.")
        print(f"Verified {len(answers)} reference plans and their maximal served sets.")
    else:
        path.write_text(json.dumps(answers, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {len(answers)} reference cases to {path}.")


if __name__ == "__main__":
    main()
