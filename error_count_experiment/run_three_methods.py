"""Run all three repair methods on one error-count benchmark variant.

The evaluator derives exact inverse edits by diffing each flawed PDDL model
against the trusted PDDL files stored with its evidence.  This avoids relying
on the human-readable repair output, which intentionally omits atom arguments.
"""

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

from hitter.maxsat import MaxSATNoSolutionError  # noqa: E402
from model.domain import Domain, Task  # noqa: E402
from model.plan import NegativePlan, PositivePlan  # noqa: E402
from model.repair import RepairEffs, RepairGoal, RepairInit, RepairPrec  # noqa: E402
from repairer import Repairer  # noqa: E402
from repairer.grounding import GroundingRepairer  # noqa: E402
from repairer.joint import JointRepairer  # noqa: E402


METHODS = ("action", "grounding", "joint")
REPAIRERS = {
    "action": Repairer,
    "grounding": GroundingRepairer,
    "joint": JointRepairer,
}

def plan_files(directory, prefix, sort_inputs=True):
    if not directory.exists():
        return []
    paths = [
        path for path in directory.iterdir()
        if path.is_file() and path.name.startswith(prefix)
        and not path.name.endswith(".idx")]
    return sorted(paths) if sort_inputs else paths


def task_dirs(domain_dir, sort_inputs=True):
    paths = [
        path for path in domain_dir.iterdir()
        if path.is_dir() and (path / (path.name + ".pddl")).exists()]
    return sorted(paths) if sort_inputs else paths


def load_instances(domain_dir, sort_inputs=True):
    """Load evidence using the ordering of the corresponding CLI entry point."""
    instances = []
    for task_dir in task_dirs(domain_dir, sort_inputs):
        task = Task(task_dir / (task_dir.name + ".pddl"))
        plans = [PositivePlan(path) for path in plan_files(
            task_dir / "white-list", "val-plan", sort_inputs)]
        for path in plan_files(
                task_dir / "black-list", "inval-plan", sort_inputs):
            idx_file = Path(str(path) + ".idx")
            if idx_file.exists():
                plans.append(NegativePlan(
                    path, int(idx_file.read_text().strip())))
        if plans:
            instances.append((task, plans))
    return instances


def atom_record(atom):
    return {
        "predicate": atom.predicate,
        "args": list(atom.args),
        "negated": bool(atom.negated),
        "pddl": atom.pddl().lower(),
    }


def repair_record(repair):
    if isinstance(repair, RepairPrec):
        component = "precNeg" if repair.atom.negated else "precPos"
        scope = "action"
    elif isinstance(repair, RepairEffs):
        component = "effNeg" if repair.atom.negated else "effPos"
        scope = "action"
    elif isinstance(repair, RepairInit):
        component = "initNeg" if repair.atom.negated else "initPos"
        scope = "grounding"
    elif isinstance(repair, RepairGoal):
        component = "goalNeg" if repair.atom.negated else "goalPos"
        scope = "grounding"
    else:
        return {
            "scope": "other", "class": repair.__class__.__name__,
            "target": str(repair.target).lower(),
        }
    return {
        "scope": scope,
        "class": repair.__class__.__name__,
        "target": str(repair.target).lower(),
        "component": component,
        "atom": atom_record(repair.atom),
        "operation": int(repair.operation),
    }


def record_key(record):
    if record["scope"] == "other":
        return ("other", record["target"], record["class"], "", 0)
    return (
        record["scope"], record["target"], record["component"],
        record["atom"]["pddl"], int(record["operation"]),
    )


def condition_literals(condition):
    if hasattr(condition, "predicate"):
        return {condition}
    if hasattr(condition, "parts"):
        return set(condition.parts)
    return set()


def effect_literals(action):
    return {effect.literal for effect in action.effects}


def fact_literals(values):
    return {value for value in values if hasattr(value, "predicate")
            and value.predicate != "="}


def goal_literals(goal):
    return condition_literals(goal)


def truth_record(scope, cls, target, component, atom, operation):
    return {
        "scope": scope,
        "class": cls,
        "target": target.lower(),
        "component": component,
        "atom": atom_record(atom),
        "operation": operation,
    }


def domain_truth(domain_dir):
    tasks = task_dirs(domain_dir)
    if not tasks:
        raise ValueError("domain has no tasks")
    flawed = Domain(domain_dir / "domain.pddl")
    trusted = Domain(tasks[0] / "white-list" / "domain.pddl")
    records = []
    for trusted_action in trusted._actions:
        flawed_action = flawed.get_action(trusted_action.name)
        for component, cls, trusted_values, flawed_values in (
                ("prec", "RepairPrec",
                 condition_literals(trusted_action.precondition),
                 condition_literals(flawed_action.precondition)),
                ("eff", "RepairEffs", effect_literals(trusted_action),
                 effect_literals(flawed_action))):
            for atom in trusted_values - flawed_values:
                suffix = "Neg" if atom.negated else "Pos"
                records.append(truth_record(
                    "action", cls, trusted_action.name,
                    component + suffix, atom, 1))
            for atom in flawed_values - trusted_values:
                suffix = "Neg" if atom.negated else "Pos"
                records.append(truth_record(
                    "action", cls, trusted_action.name,
                    component + suffix, atom, -1))
    return records


def task_truth(task_dir):
    flawed = Task(task_dir / (task_dir.name + ".pddl"))
    trusted = Task(task_dir / "white-list" / "task.pddl")
    records = []
    for component, cls, trusted_values, flawed_values in (
            ("initPos", "RepairInit", fact_literals(trusted.init),
             fact_literals(flawed.init)),
            ("goalPos", "RepairGoal", goal_literals(trusted.goal),
             goal_literals(flawed.goal))):
        for atom in trusted_values - flawed_values:
            records.append(truth_record(
                "grounding", cls, task_dir.name, component, atom, 1))
        for atom in flawed_values - trusted_values:
            records.append(truth_record(
                "grounding", cls, task_dir.name, component, atom, -1))
    return records


def derive_truth(domain_dir):
    records = domain_truth(domain_dir)
    for task_dir in task_dirs(domain_dir):
        records.extend(task_truth(task_dir))
    keys = [record_key(record) for record in records]
    if len(keys) != len(set(keys)):
        raise ValueError("duplicate exact truth edits")
    return sorted(records, key=record_key)


def run_one(domain_dir, method, output):
    started = time.monotonic()
    result = {
        "domain": domain_dir.name,
        "method": method,
        "status": "error",
    }
    try:
        truth = derive_truth(domain_dir)
        # Keep the oracle diff even if repair construction later fails.  This
        # lets aggregate recall count failed methods as zero instead of losing
        # the entire domain from the report.
        result["truth"] = truth
        repairer = REPAIRERS[method](
            Domain(domain_dir / "domain.pddl"),
            load_instances(domain_dir))
        returned = sorted(
            (repair_record(repair) for repair in repairer._repairs),
            key=record_key)
        result.update(status="ok", returned=returned)
    except MaxSATNoSolutionError as exc:
        result.update(status="no_solution", error=repr(exc))
    except Exception as exc:
        result.update(status="error", error=repr(exc))
    result["seconds"] = round(time.monotonic() - started, 6)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result.get(key) for key in (
        "domain", "method", "status", "seconds", "error")}))


def metric_counts(truth_records, returned_records):
    truth = {record_key(record) for record in truth_records}
    returned = {record_key(record) for record in returned_records}
    exact = truth & returned
    counts = {}
    for scope in ("all", "action", "grounding"):
        scope_truth = truth if scope == "all" else {
            key for key in truth if key[0] == scope}
        scope_returned = returned if scope == "all" else {
            key for key in returned if key[0] == scope}
        scope_exact = scope_truth & scope_returned
        counts[scope] = {
            "truth": len(scope_truth),
            "returned": len(scope_returned),
            "exact": len(scope_exact),
        }
    return counts


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def aggregate(results):
    rows = []
    for method in METHODS:
        selected = [row for row in results if row["method"] == method]
        status = Counter(row["status"] for row in selected)
        totals = {scope: Counter() for scope in ("all", "action", "grounding")}
        for row in selected:
            truth = row.get("truth")
            if truth is None:
                # Truth is independent of the repair method. Recover it from
                # another method's result for the same domain after timeouts.
                truth = next(other["truth"] for other in results
                             if other["domain"] == row["domain"]
                             and "truth" in other)
            counts = metric_counts(truth, row.get("returned", []))
            for scope, values in counts.items():
                totals[scope].update(values)
        all_counts = totals["all"]
        action_counts = totals["action"]
        grounding_counts = totals["grounding"]
        rows.append({
            "method": method,
            "domains": len(selected),
            "ok": status["ok"],
            "timeout": status["timeout"],
            "no_solution": status["no_solution"],
            "error": status["error"],
            "solved_rate": ratio(status["ok"], len(selected)),
            "truth_edits": all_counts["truth"],
            "returned_edits": all_counts["returned"],
            "exact_edits": all_counts["exact"],
            "precision": ratio(all_counts["exact"], all_counts["returned"]),
            "recall": ratio(all_counts["exact"], all_counts["truth"]),
            "action_returned": action_counts["returned"],
            "action_exact": action_counts["exact"],
            "action_precision": ratio(
                action_counts["exact"], action_counts["returned"]),
            "action_recall": ratio(
                action_counts["exact"], action_counts["truth"]),
            "grounding_returned": grounding_counts["returned"],
            "grounding_exact": grounding_counts["exact"],
            "grounding_precision": ratio(
                grounding_counts["exact"], grounding_counts["returned"]),
            "grounding_recall": ratio(
                grounding_counts["exact"], grounding_counts["truth"]),
            "mean_seconds_all_domains": sum(
                row["seconds"] for row in selected) / len(selected),
        })
    return rows


def per_domain_rows(results):
    rows = []
    for result in sorted(results, key=lambda row: (row["domain"], row["method"])):
        truth = result.get("truth")
        if truth is None:
            truth = next(other["truth"] for other in results
                         if other["domain"] == result["domain"]
                         and "truth" in other)
        counts = metric_counts(truth, result.get("returned", []))
        overall = counts["all"]
        rows.append({
            "domain": result["domain"], "method": result["method"],
            "status": result["status"], "seconds": result["seconds"],
            "truth_edits": overall["truth"],
            "returned_edits": overall["returned"],
            "exact_edits": overall["exact"],
            "precision": ratio(overall["exact"], overall["returned"]),
            "recall": ratio(overall["exact"], overall["truth"]),
            "action_truth": counts["action"]["truth"],
            "action_returned": counts["action"]["returned"],
            "action_exact": counts["action"]["exact"],
            "grounding_truth": counts["grounding"]["truth"],
            "grounding_returned": counts["grounding"]["returned"],
            "grounding_exact": counts["grounding"]["exact"],
        })
    return rows


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parent_run(args):
    benchmark = args.benchmark.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    domains = sorted(path for path in benchmark.iterdir()
                     if path.is_dir() and (path / "domain.pddl").exists())
    jobs = [(domain, method) for domain in domains for method in METHODS]
    previous_file = output / "results.json"
    previous_results = {}
    if previous_file.exists():
        previous_results = {
            (row["domain"], row["method"]): row
            for row in json.loads(previous_file.read_text())}

    def execute(job):
        domain, method = job
        result_file = output / "raw" / (domain.name + "__" + method + ".json")
        if result_file.exists():
            result = json.loads(result_file.read_text())
            print(result["domain"], result["method"], result["status"],
                  result["seconds"], "(cached)", flush=True)
            return result
        previous = previous_results.get((domain.name, method))
        if previous is not None and previous.get("status") == "timeout":
            result_file.parent.mkdir(parents=True, exist_ok=True)
            result_file.write_text(json.dumps(previous, indent=2) + "\n")
            print(previous["domain"], previous["method"], "timeout",
                  previous["seconds"], "(cached)", flush=True)
            return previous
        cmd = [
            sys.executable, str(Path(__file__).resolve()), "--run-one",
            str(domain), method, str(result_file),
        ]
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)},
                capture_output=True, text=True, timeout=args.timeout)
            if result_file.exists():
                result = json.loads(result_file.read_text())
            else:
                result = {
                    "domain": domain.name, "method": method,
                    "status": "error", "error": proc.stderr.strip(),
                    "seconds": round(time.monotonic() - started, 6),
                }
        except subprocess.TimeoutExpired:
            result = {
                "domain": domain.name, "method": method,
                "status": "timeout",
                "seconds": round(time.monotonic() - started, 6),
            }
            result_file.parent.mkdir(parents=True, exist_ok=True)
            result_file.write_text(json.dumps(result, indent=2) + "\n")
        print(result["domain"], result["method"], result["status"],
              result["seconds"], flush=True)
        return result

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        results = list(executor.map(execute, jobs))

    summary = aggregate(results)
    domain_rows = per_domain_rows(results)
    (output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    write_csv(output / "summary.csv", summary)
    write_csv(output / "per-domain.csv", domain_rows)
    (output / "run-config.json").write_text(json.dumps({
        "benchmark": str(benchmark), "domains": len(domains),
        "methods": list(METHODS), "workers": args.workers,
        "timeout_seconds": args.timeout,
        "precision": "micro exact inverse edits / all returned edits",
        "recall": "micro recovered inverse edits / all true inverse edits; failures count as zero",
    }, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "benchmark", nargs="?", type=Path,
        default=ROOT / "benchmarks/mixed")
    parser.add_argument(
        "--output", type=Path,
        default=ROOT / "error_count_experiment/results")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--run-one", nargs=3, metavar=("DOMAIN", "METHOD", "OUTPUT"))
    args = parser.parse_args()
    if args.run_one:
        domain, method, output = args.run_one
        run_one(Path(domain), method, Path(output))
    else:
        parent_run(args)


if __name__ == "__main__":
    main()
