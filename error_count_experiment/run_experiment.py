"""Run ActionRepair, GroundingRepair, and JointRepair on all variants."""

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "error_count_experiment/run_three_methods.py"


def run_variant(args, variant):
    output = args.output / variant.name
    command = [
        sys.executable,
        str(RUNNER),
        str(variant),
        "--output", str(output),
        "--workers", str(args.domain_workers),
        "--timeout", str(args.timeout),
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": str(args.hash_seed),
        },
        text=True,
        capture_output=True,
    )
    return {
        "variant": variant.name,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--data", type=Path, default=ROOT / "error_count_experiment/data")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "error_count_experiment/results")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--domain-workers", type=int, default=2,
        help="workers inside each variant; total concurrency stays bounded")
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--hash-seed", type=int, default=0)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    variants = sorted(
        path for path in args.data.iterdir()
        if path.is_dir() and (path / "DATASET.json").exists())
    with ThreadPoolExecutor(
            max_workers=min(args.workers, len(variants))) as executor:
        results = list(executor.map(
            lambda variant: run_variant(args, variant), variants))

    failures = []
    for result in results:
        print(result["variant"], result["returncode"], flush=True)
        if result["returncode"] != 0:
            failures.append(result)
    (args.output / "run-log.json").write_text(
        json.dumps(results, indent=2) + "\n")
    (args.output / "run-config.json").write_text(json.dumps({
        "data": str(args.data.resolve()),
        "variants": [path.name for path in variants],
        "variant_workers": min(args.workers, len(variants)),
        "domain_workers_per_variant": args.domain_workers,
        "repair_timeout_seconds": args.timeout,
        "python_hash_seed": args.hash_seed,
        "method_display_names": {
            "action": "ActionRepair",
            "grounding": "GroundingRepair",
            "joint": "JointRepair",
        },
    }, indent=2) + "\n")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
