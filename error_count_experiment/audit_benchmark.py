"""Audit Experiment 7 structure, counts, nesting, and edit exposure."""

import argparse
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from error_count_experiment.run_three_methods import derive_truth  # noqa: E402


def domain_dirs(variant):
    return sorted(
        path for path in variant.iterdir()
        if path.is_dir() and (path / "domain.pddl").exists())


def truth_keys(domain):
    return {
        (
            row["scope"], row["target"], row["component"],
            row["atom"]["pddl"], int(row["operation"]))
        for row in derive_truth(domain)
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "data", nargs="?", type=Path, default=ROOT / "error_count_experiment/data")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    summary = json.loads((args.data / "summary.json").read_text())
    failures = []
    truth = {}

    expected_domains = None
    for variant_row in summary["variants"]:
        name = variant_row["variant"]
        variant = args.data / name
        domains = domain_dirs(variant)
        names = {domain.name for domain in domains}
        if expected_domains is None:
            expected_domains = names
        elif names != expected_domains:
            failures.append({
                "variant": name,
                "reason": "domain-set-mismatch",
                "missing": sorted(expected_domains - names),
                "extra": sorted(names - expected_domains),
            })
        expected_count = len(summary.get("selected_domains", names))
        if len(domains) != expected_count:
            failures.append({
                "variant": name,
                "reason": "unexpected-domain-count",
                "expected": expected_count,
                "actual": len(domains),
            })

        truth[name] = {}
        for domain in domains:
            rows = json.loads((domain / "metadata.json").read_text())
            exposure = json.loads((domain / "EXPOSURE.json").read_text())
            if len(rows) != 10:
                failures.append({
                    "variant": name, "domain": domain.name,
                    "reason": "expected-10-tasks", "actual": len(rows),
                })
            if (not summary.get("allow_joint_masking")
                    and not all(row.get("exposed") for row in exposure)):
                failures.append({
                    "variant": name, "domain": domain.name,
                    "reason": "unexposed-error",
                })
            keys = truth_keys(domain)
            expected = (
                variant_row["action_errors_per_domain"]
                + variant_row["grounding_errors_per_domain"])
            if len(keys) != expected:
                failures.append({
                    "variant": name, "domain": domain.name,
                    "reason": "truth-count-mismatch",
                    "expected": expected, "actual": len(keys),
                })
            truth[name][domain.name] = keys

    for action_count in summary["action_levels"]:
        for domain in sorted(expected_domains or []):
            previous = set()
            for grounding_count in summary["grounding_levels"]:
                name = f"a{action_count}-g{grounding_count}"
                current = truth[name][domain]
                if not previous <= current:
                    failures.append({
                        "variant": name, "domain": domain,
                        "reason": "grounding-level-not-nested",
                    })
                previous = current
    for grounding_count in summary["grounding_levels"]:
        for domain in sorted(expected_domains or []):
            previous = set()
            for action_count in summary["action_levels"]:
                name = f"a{action_count}-g{grounding_count}"
                current = truth[name][domain]
                if not previous <= current:
                    failures.append({
                        "variant": name,
                        "domain": domain,
                        "reason": "action-level-not-nested",
                    })
                previous = current

    result = {
        "ok": not failures,
        "variants": len(summary["variants"]),
        "domains_per_variant": len(expected_domains or []),
        "failures": failures,
    }
    output = args.output or args.data / "AUDIT.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
