"""Aggregate Experiment 7 results and write paper-facing tables."""

import argparse
import csv
import json
from pathlib import Path


METHOD_NAMES = {
    "action": "ActionRepair",
    "grounding": "GroundingRepair",
    "joint": "JointRepair",
}


def percent(value):
    return "-" if value is None else f"{100 * value:.2f}%"


def number(value):
    return "-" if value is None else f"{value:.3f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="?", type=Path,
                        default=Path("error_count_experiment/results"))
    parser.add_argument("--data", type=Path, default=Path("error_count_experiment/data"))
    args = parser.parse_args()
    rows = []
    for variant in sorted(
            path for path in args.results.iterdir()
            if path.is_dir() and (path / "summary.json").exists()):
        dataset = json.loads(
            (args.data / variant.name / "DATASET.json").read_text())
        for row in json.loads((variant / "summary.json").read_text()):
            output = dict(row)
            output.update({
                "variant": variant.name,
                "action_errors_per_domain":
                    dataset["action_errors_per_domain"],
                "grounding_errors_per_domain":
                    dataset["grounding_errors_per_domain"],
                "method_name": METHOD_NAMES.get(
                    row["method"], row["method"]),
                "mean_repairs": (
                    row["returned_edits"] / row["ok"]
                    if row["ok"] else None),
                "mean_seconds": row.get("mean_seconds_all_domains"),
            })
            rows.append(output)

    fields = [
        "variant", "action_errors_per_domain",
        "grounding_errors_per_domain", "method_name",
        "domains", "ok", "no_solution", "timeout", "error",
        "solved_rate", "truth_edits", "returned_edits", "exact_edits",
        "precision", "recall", "action_precision", "action_recall",
        "grounding_precision", "grounding_recall",
        "mean_repairs", "mean_seconds",
    ]
    with (args.results / "aggregate.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows({
            field: row.get(field, "") for field in fields
        } for row in rows)

    lines = [
        "# Experiment 7: Mixed Error-Count Ablation",
        "",
        "| A/domain | G/domain | Method | Solved | NS | TO | P | R | "
        "Action P/R | Grounding P/R | Repairs | Runtime |",
        "|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in sorted(rows, key=lambda item: (
            item["action_errors_per_domain"],
            item["grounding_errors_per_domain"],
            item["method_name"])):
        lines.append(
            "| {a} | {g} | {method} | {ok}/{domains} | {ns} | {to} | "
            "{p} | {r} | "
            "{ap}/{ar} | {gp}/{gr} | {repairs} | {seconds}s |".format(
                a=row["action_errors_per_domain"],
                g=row["grounding_errors_per_domain"],
                method=row["method_name"],
                ok=row["ok"],
                domains=row["domains"],
                ns=row["no_solution"],
                to=row["timeout"],
                p=percent(row.get("precision")),
                r=percent(row.get("recall")),
                ap=percent(row.get("action_precision")),
                ar=percent(row.get("action_recall")),
                gp=percent(row.get("grounding_precision")),
                gr=percent(row.get("grounding_recall")),
                repairs=number(row.get("mean_repairs")),
                seconds=number(row.get("mean_seconds")),
            ))
    report = "\n".join(lines) + "\n"
    (args.results / "REPORT.md").write_text(report)
    print(report)


if __name__ == "__main__":
    main()
