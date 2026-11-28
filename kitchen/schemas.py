"""Read the shared kitchen data and describe the service plan format."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

JsonObject = dict[str, Any]
DATA_DIR = Path(__file__).resolve().parents[1] / "data"
UNSERVED_REASONS = ("stock", "dietary", "equipment", "deadline")

PLAN_FORMAT = """Return one JSON object with an "orders" array containing exactly one
entry per order ID. A served entry has the fields:
{"order_id":"o1","status":"served","recipe_id":"example","substitutions":{},
 "ingredients":{"ingredient":2},"steps":[{"step_id":"prep","start":0}]}.
Use the requested dish as recipe_id. Each substitution maps an original
ingredient to an approved replacement. Ingredients are the actual quantities
for the full order after scaling and substitution. Each scheduled step lists its
catalog step ID and integer start minute. Durations and equipment come from the
catalog. An unserved entry has the fields:
{"order_id":"o2","status":"unserved","reason":"stock"}.
Use dietary when all variants violate restrictions, stock when the selected
batch and the order exceed available ingredients, equipment for missing or
oversubscribed equipment, and deadline when the recipe cannot finish in
time even without equipment contention."""


@dataclass
class PlanRun:
    initial_plan: JsonObject
    plan: JsonObject
    trace: list[JsonObject]


def read_json(path: Path) -> Any:
    """Read a local JSON document."""
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[JsonObject]:
    """Read JSON objects, reporting the source line for a broken record."""
    records = []
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    raise ValueError("expected a JSON object")
            except ValueError as exc:
                raise ValueError(f"{path}:{line_number}: {exc}") from exc
            records.append(record)
    return records


def decode_json_object(value: str) -> JsonObject:
    """Read a model's JSON object, including an optionally fenced chat reply."""
    fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", value, re.I | re.S)
    result = json.loads(fenced[1] if fenced else value)
    if not isinstance(result, dict):
        raise ValueError("expected a JSON object")
    return result
