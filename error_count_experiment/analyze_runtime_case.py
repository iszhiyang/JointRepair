"""Measure first-iteration JointRepair conflict pressure for one domain."""

import argparse
import json
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from error_count_experiment.run_three_methods import load_instances  # noqa: E402
from model.domain import Domain, configure_task_repair_names  # noqa: E402
from model.plan import NegativePlan, positive_plan_context  # noqa: E402


def analyze(domain_dir):
    domain = Domain(domain_dir / "domain.pddl")
    instances = load_instances(domain_dir)
    configure_task_repair_names(instances)
    for task, plans in instances:
        for plan in plans:
            plan._var_mapping = []
            plan.compute_subs(domain, task)

    started = time.monotonic()
    failed_positive = 0
    failed_negative = 0
    conflicts = 0
    conflict_literals = 0
    largest_conflict = 0
    repair_universe = set()
    execute_seconds = 0.0
    conflict_seconds = 0.0

    for task, plans in instances:
        context = positive_plan_context(plans, domain, task)
        positive_failed = False
        ordered = sorted(
            plans, key=lambda plan: isinstance(plan, NegativePlan))
        for plan in ordered:
            if isinstance(plan, NegativePlan) and positive_failed:
                continue
            before = time.monotonic()
            succeeded = plan.execute(domain, task)
            execute_seconds += time.monotonic() - before
            if succeeded:
                continue
            if isinstance(plan, NegativePlan):
                failed_negative += 1
            else:
                failed_positive += 1
                positive_failed = True

            before = time.monotonic()
            if isinstance(plan, NegativePlan):
                domain_conflict = set(
                    plan.compute_conflict(domain, task, context))
            else:
                domain_conflict = set(plan.compute_conflict(domain))
            grounding = plan.compute_grounding_conflict(
                domain, task, context)
            if isinstance(grounding, set):
                grounding = [grounding]
            if not grounding:
                grounding = [set()]
            combined = domain_conflict | set(grounding[0])
            conflict_seconds += time.monotonic() - before
            if not combined:
                continue
            conflicts += 1
            conflict_literals += len(combined)
            largest_conflict = max(largest_conflict, len(combined))
            repair_universe.update(combined)

    return {
        "domain": domain_dir.name,
        "tasks": len(instances),
        "positive_plans": sum(
            not isinstance(plan, NegativePlan)
            for _, plans in instances for plan in plans),
        "negative_plans": sum(
            isinstance(plan, NegativePlan)
            for _, plans in instances for plan in plans),
        "failed_positive": failed_positive,
        "failed_negative": failed_negative,
        "conflicts": conflicts,
        "conflict_literals": conflict_literals,
        "mean_conflict_size": (
            conflict_literals / conflicts if conflicts else 0),
        "largest_conflict": largest_conflict,
        "repair_universe": len(repair_universe),
        "execute_seconds": execute_seconds,
        "conflict_seconds": conflict_seconds,
        "total_seconds": time.monotonic() - started,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("domain", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.domain), indent=2))


if __name__ == "__main__":
    main()
