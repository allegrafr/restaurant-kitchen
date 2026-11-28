"""Score service plans and summarize one or more experiment logs."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from statistics import median

from kitchen.schemas import JsonObject, read_jsonl
from kitchen.validator import validate


def score_plan(scenario: JsonObject, catalog: JsonObject, plan: JsonObject,
               answer: JsonObject) -> JsonObject:
    report = validate(scenario, catalog, plan)
    served = list(report.valid_served_ids)
    maximum = answer["max_served"]
    issues = [asdict(issue) for issue in report.issues]
    if not issues and len(served) < maximum:
        issues.append({"code": "missed_orders", "message": f"Served {len(served)} of {maximum}."})
    if not issues:
        accepted = next((outcome for outcome in answer["outcomes"]
                         if outcome["served_ids"] == served), None)
        if accepted is None or report.unserved_reasons != accepted["unserved_reasons"]:
            issues.append({"code": "unserved_reason",
                           "message": "Unserved reasons do not match the service constraints."})
    return {
        "passed": not issues, "valid_orders_served": len(served), "achievable_orders": maximum,
        "violations": dict(Counter(issue["code"] for issue in issues)), "issues": issues,
    }


def _table_row(label: str, split: str, category: str, rows: list[JsonObject]) -> str:
    scored = [row for row in rows if row.get("status") == "scored"]
    scores = [row["score"] for row in scored]
    passed = sum(score["passed"] for score in scores)
    served = sum(score["valid_orders_served"] for score in scores)
    achievable = sum(score["achievable_orders"] for score in scores)
    recovered = sum(row["initial_score"] is not None and not row["initial_score"]["passed"]
                    and row["score"]["passed"] for row in scored)
    times = [row["elapsed_seconds"] for row in scored if row["elapsed_seconds"] is not None]
    usage = [row["usage"] for row in scored if row["usage"] is not None]

    rate = f"{passed}/{len(scored)} ({passed / len(scored):.0%})" if scored else "–"
    fulfillment = f"{served}/{achievable}" if achievable else "–"
    repairs = str(recovered) if any(row["initial_score"] is not None for row in scored) else "–"
    median_seconds = f"{median(times):.2f}" if times else "–"
    calls = str(sum(item["calls"] for item in usage)) if usage else "–"
    tokens = str(sum(item["input_tokens"] + item["output_tokens"] for item in usage)) if usage else "–"
    return (f"| {label} | {split} | {category} | {len(scored)}/{len(rows)} | {rate} | "
            f"{fulfillment} | {repairs} | {median_seconds} | {calls} | {tokens} |")


def summarize(logs: list[Path]) -> str:
    lines = [
        "| System | Split | Cases | Scored | Passed | Orders served / achievable | Recovered | "
        "Median seconds | API calls | API tokens |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    runs = []
    for path in logs:
        grouped = defaultdict(list)
        for row in read_jsonl(path):
            grouped[(row["system"], row["model"], row["split"])].append(row)
        for (system, model, split), rows in grouped.items():
            label = f"{system} ({model})".replace("|", "\\|")
            lines.append(_table_row(label, split, "All", rows))
            for category in sorted({row["category"] for row in rows}):
                lines.append(_table_row(label, split, category,
                                        [row for row in rows if row["category"] == category]))
            violations: Counter[str] = Counter()
            scored = {}
            for row in rows:
                if row["status"] == "scored":
                    violations.update(row["score"]["violations"])
                    scored[row["scenario_id"]] = row["score"]
            runs.append((label, split, scored, violations))

    lines.append("")
    for label, split, _, violations in runs:
        breakdown = ", ".join(f"{code} ({count})" for code, count in sorted(violations.items()))
        lines.append(f"- {label}, {split} violations — {breakdown or 'none recorded'}")

    for split in sorted({run[1] for run in runs}):
        matching = [(label, scores) for label, run_split, scores, _ in runs if run_split == split]
        if len(matching) < 2:
            continue
        shared = set.intersection(*(set(scores) for _, scores in matching))
        if shared:
            counts = ", ".join(
                f"{label} {sum(scores[key]['passed'] for key in shared)}/{len(shared)} passed"
                for label, scores in matching
            )
            lines.append(f"- Paired {split} comparison on {len(shared)} jointly scored cases — {counts}")
        else:
            lines.append(f"- No jointly scored cases for the paired {split} comparison.")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    print(summarize(args.logs))


if __name__ == "__main__":
    main()
