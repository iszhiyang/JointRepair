"""Evaluate weighted Joint repair on a domain-structured mixed benchmark."""

import argparse
import csv
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from error_count_experiment.run_three_methods import (  # noqa: E402
    derive_truth,
    load_instances,
    metric_counts,
    repair_record,
)
from cost_experiment.cost_models import build_cost_model, is_action_repair  # noqa: E402
from cost_experiment.weighted_joint import WeightedJointRepairer  # noqa: E402
from hitter.maxsat import MaxSATNoSolutionError  # noqa: E402
from model.domain import Domain, Task  # noqa: E402
from model.plan import PositivePlan  # noqa: E402


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def evidence_scope(instances):
    """Count distinct grounded action instances occurring in the evidence."""
    grounded = defaultdict(set)
    for task, plans in instances:
        for plan in plans:
            for step in plan._steps:
                grounded[step[0].lower()].add((task.name, tuple(step[1:])))
    return {action: len(instances) for action, instances in grounded.items()}


def trusted_plan_preservation(domain_dir, repairs):
    repaired_domain = Domain(domain_dir / "domain.pddl")
    repaired_domain.repairs = {
        repair for repair in repairs if is_action_repair(repair)}
    repaired_domain.update()
    total = 0
    preserved = 0
    for task_dir in sorted(
            path for path in domain_dir.iterdir()
            if path.is_dir() and (path / (path.name + ".pddl")).exists()):
        task = Task(task_dir / "white-list" / "task.pddl")
        for plan_file in sorted((task_dir / "white-list").glob("val-plan*")):
            if plan_file.name.endswith(".idx"):
                continue
            total += 1
            plan = PositivePlan(plan_file)
            plan.compute_subs(repaired_domain, task)
            preserved += bool(plan.execute(repaired_domain, task))
    return {"total": total, "preserved": preserved}


def run_one(domain_dir, config_file, output_file):
    started = time.monotonic()
    config = json.loads(config_file.read_text())
    result = {
        "domain": domain_dir.name,
        "config": config["name"],
        "cost_model": config,
        "status": "error",
    }
    try:
        truth = derive_truth(domain_dir)
        result["truth"] = truth
        domain = Domain(domain_dir / "domain.pddl")
        instances = load_instances(domain_dir)
        scope = evidence_scope(instances)
        integer_cost, reported_cost = build_cost_model(
            config, scope, {"action", "grounding"})
        repairer = WeightedJointRepairer(
            domain, instances, integer_cost, reported_cost)
        repairs = set(repairer._repairs)
        returned = []
        for repair in repairs:
            record = repair_record(repair)
            record["cost"] = float(reported_cost(repair))
            record["affected_ground_actions"] = (
                scope.get(repair.target.lower(), 0)
                if is_action_repair(repair) else 0)
            returned.append(record)
        returned.sort(key=lambda row: json.dumps(row, sort_keys=True))
        result.update(
            status="ok",
            returned=returned,
            repair_count=len(repairs),
            action_edits=sum(is_action_repair(repair) for repair in repairs),
            grounding_edits=sum(
                not is_action_repair(repair) for repair in repairs),
            total_repair_cost=repairer.total_cost,
            evidence_scope=scope,
            trusted_plan_preservation=trusted_plan_preservation(
                domain_dir, repairs),
        )
    except MaxSATNoSolutionError as exc:
        result.update(status="no_solution", error=repr(exc))
    except Exception as exc:
        result.update(status="error", error=repr(exc))
    result["seconds"] = round(time.monotonic() - started, 6)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(result, indent=2) + "\n")


def flatten(result, fallback_truth):
    truth = result.get("truth", fallback_truth)
    counts = metric_counts(truth, result.get("returned", []))
    all_counts = counts["all"]
    action = counts["action"]
    grounding = counts["grounding"]
    preservation = result.get("trusted_plan_preservation", {})
    return {
        "domain": result["domain"],
        "config": result["config"],
        "status": result["status"],
        "seconds": result["seconds"],
        "truth": all_counts["truth"],
        "returned": all_counts["returned"],
        "exact": all_counts["exact"],
        "precision": ratio(all_counts["exact"], all_counts["returned"]),
        "recall": ratio(all_counts["exact"], all_counts["truth"]),
        "action_truth": action["truth"],
        "action_returned": action["returned"],
        "action_exact": action["exact"],
        "action_precision": ratio(action["exact"], action["returned"]),
        "action_recall": ratio(action["exact"], action["truth"]),
        "grounding_truth": grounding["truth"],
        "grounding_returned": grounding["returned"],
        "grounding_exact": grounding["exact"],
        "grounding_precision": ratio(
            grounding["exact"], grounding["returned"]),
        "grounding_recall": ratio(
            grounding["exact"], grounding["truth"]),
        "action_edits": result.get("action_edits", 0),
        "grounding_edits": result.get("grounding_edits", 0),
        "total_repair_cost": result.get("total_repair_cost"),
        "trusted_plans": preservation.get("total", 0),
        "trusted_plans_preserved": preservation.get("preserved", 0),
        "error": result.get("error", ""),
    }


def aggregate(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["config"]].append(row)
    output = []
    for config, values in sorted(grouped.items()):
        status = Counter(row["status"] for row in values)
        returned = sum(row["returned"] for row in values)
        exact = sum(row["exact"] for row in values)
        truth = sum(row["truth"] for row in values)
        action_returned = sum(row["action_returned"] for row in values)
        action_exact = sum(row["action_exact"] for row in values)
        action_truth = sum(row["action_truth"] for row in values)
        grounding_returned = sum(row["grounding_returned"] for row in values)
        grounding_exact = sum(row["grounding_exact"] for row in values)
        grounding_truth = sum(row["grounding_truth"] for row in values)
        trusted = sum(row["trusted_plans"] for row in values)
        preserved = sum(row["trusted_plans_preserved"] for row in values)
        ok = [row for row in values if row["status"] == "ok"]
        output.append({
            "config": config,
            "domains": len(values),
            "ok": status["ok"],
            "no_solution": status["no_solution"],
            "timeout": status["timeout"],
            "error": status["error"],
            "solved_rate": ratio(status["ok"], len(values)),
            "returned": returned,
            "exact": exact,
            "precision": ratio(exact, returned),
            "recall": ratio(exact, truth),
            "action_precision": ratio(action_exact, action_returned),
            "action_recall": ratio(action_exact, action_truth),
            "grounding_precision": ratio(
                grounding_exact, grounding_returned),
            "grounding_recall": ratio(
                grounding_exact, grounding_truth),
            "mean_action_edits": ratio(
                sum(row["action_edits"] for row in ok), len(ok)),
            "mean_grounding_edits": ratio(
                sum(row["grounding_edits"] for row in ok), len(ok)),
            "mean_repairs": ratio(
                sum(row["returned"] for row in ok), len(ok)),
            "mean_total_cost": ratio(
                sum(row["total_repair_cost"] for row in ok), len(ok)),
            "mean_seconds": ratio(
                sum(row["seconds"] for row in values), len(values)),
            "plan_preservation": ratio(preserved, trusted),
            "collateral_failure": ratio(trusted - preserved, trusted),
        })
    return output


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parent_run(args):
    benchmark = args.benchmark.resolve()
    configs = sorted(args.configs.glob("*.json"))
    if not args.include_oracle:
        configs = [path for path in configs if path.stem != "oracle-source"]
    domains = sorted(
        path for path in benchmark.iterdir()
        if path.is_dir() and (path / "domain.pddl").exists())
    jobs = [(domain, config) for domain in domains for config in configs]
    args.output.mkdir(parents=True, exist_ok=True)

    def execute(job):
        domain, config = job
        output_file = args.output / "raw" / (
            domain.name + "__" + config.stem + ".json")
        command = [
            sys.executable, str(Path(__file__).resolve()),
            "--run-one", str(domain), str(config), str(output_file),
        ]
        started = time.monotonic()
        try:
            subprocess.run(
                command, cwd=ROOT,
                env={**os.environ, "PYTHONPATH": str(ROOT),
                     "PYTHONDONTWRITEBYTECODE": "1",
                     "PYTHONHASHSEED": str(args.hash_seed)},
                capture_output=True, text=True, timeout=args.timeout,
                check=False)
            if output_file.exists():
                result = json.loads(output_file.read_text())
            else:
                result = {
                    "domain": domain.name, "config": config.stem,
                    "status": "error", "seconds": time.monotonic() - started,
                    "error": "worker produced no result",
                }
        except subprocess.TimeoutExpired:
            result = {
                "domain": domain.name, "config": config.stem,
                "status": "timeout", "seconds": args.timeout,
            }
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_text(json.dumps(result, indent=2) + "\n")
        print(domain.name, config.stem, result["status"],
              result["seconds"], flush=True)
        return result

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        results = list(executor.map(execute, jobs))

    truth_by_domain = {
        domain.name: derive_truth(domain) for domain in domains}
    rows = [flatten(result, truth_by_domain[result["domain"]])
            for result in results]
    summary = aggregate(rows)
    (args.output / "results.json").write_text(
        json.dumps(results, indent=2) + "\n")
    (args.output / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n")
    (args.output / "run-config.json").write_text(json.dumps({
        "benchmark": str(benchmark),
        "domains": len(domains),
        "configs": [json.loads(path.read_text()) for path in configs],
        "workers": args.workers,
        "timeout_seconds": args.timeout,
        "python_hash_seed": args.hash_seed,
        "scope": "distinct (task, grounded action) instances in all evidence plans",
    }, indent=2) + "\n")
    write_csv(args.output / "per-domain.csv", rows)
    write_csv(args.output / "summary.csv", summary)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "benchmark", nargs="?", type=Path,
        default=ROOT / "benchmarks/mixed")
    parser.add_argument(
        "--configs", type=Path, default=ROOT / "cost_experiment/configs")
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "cost_experiment/results")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--hash-seed", type=int, default=0)
    parser.add_argument("--include-oracle", action="store_true")
    parser.add_argument(
        "--run-one", nargs=3,
        metavar=("DOMAIN", "CONFIG", "OUTPUT"))
    args = parser.parse_args()
    if args.run_one:
        domain, config, output = args.run_one
        run_one(Path(domain), Path(config), Path(output))
    else:
        parent_run(args)


if __name__ == "__main__":
    main()
