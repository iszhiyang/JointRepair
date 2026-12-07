import argparse
import csv
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.getcwd())

from model.domain import Domain, Task
from model.plan import NegativePlan, PositivePlan
from repairer.grounding import GroundingRepairer


def task_names(domain_root):
    return sorted(
        name for name in os.listdir(domain_root)
        if os.path.isdir(os.path.join(domain_root, name))
        and os.path.exists(os.path.join(domain_root, name, name + ".pddl")))


def plan_names(plan_dir, prefix):
    if not os.path.isdir(plan_dir):
        return []
    return sorted(
        name for name in os.listdir(plan_dir)
        if name.startswith(prefix) and "idx" not in name)


def load_task(domain_root, task_name, args):
    task_dir = os.path.join(domain_root, task_name)
    task = Task(os.path.join(task_dir, task_name + ".pddl"))
    plans = []

    if not args.ignore_white_list:
        white_dir = os.path.join(task_dir, args.white_list_dir)
        for name in plan_names(white_dir, args.white_plan):
            plans.append(PositivePlan(os.path.join(white_dir, name)))

    if not args.ignore_black_list:
        black_dir = os.path.join(task_dir, args.black_list_dir)
        for name in plan_names(black_dir, args.black_plan):
            plan_file = os.path.join(black_dir, name)
            idx_file = plan_file + ".idx"
            if not os.path.exists(idx_file):
                continue
            with open(idx_file) as f:
                idx = int(f.readline())
            plans.append(NegativePlan(plan_file, idx))

    return task, plans


def child(args):
    start = time.time()
    domain_root = os.path.join(args.root, args.domain)
    domain = Domain(os.path.join(domain_root, args.domain_file))
    task, plans = load_task(domain_root, args.task, args)

    outfile_dir = os.path.join(args.out_root, "task-repairs", args.domain)
    os.makedirs(outfile_dir, exist_ok=True)
    outfile = os.path.join(outfile_dir, args.task + ".repairs")

    if len(plans) == 0:
        open(outfile, "w").close()
        repairs = 0
    else:
        repairer = GroundingRepairer(domain, [(task, plans)])
        repairer.write(outfile)
        with open(outfile) as f:
            repairs = sum(1 for line in f if line.strip())

    print(json.dumps({
        "domain": args.domain,
        "task": args.task,
        "plans": len(plans),
        "repairs": repairs,
        "runtime_sec": round(time.time() - start, 3),
        "outfile": outfile,
    }), flush=True)


def discover_tasks(args):
    jobs = []
    for domain in sorted(os.listdir(args.root)):
        domain_root = os.path.join(args.root, domain)
        if not os.path.isdir(domain_root):
            continue
        if not os.path.exists(os.path.join(domain_root, args.domain_file)):
            continue
        for task in task_names(domain_root):
            jobs.append((domain, task))
    return jobs


def run_job(args, domain, task):
    log_dir = os.path.join(args.out_root, "task-logs", domain)
    os.makedirs(log_dir, exist_ok=True)
    stdout_file = os.path.join(log_dir, task + ".stdout")
    stderr_file = os.path.join(log_dir, task + ".stderr")

    cmd = [
        sys.executable,
        __file__,
        "--child",
        "--root",
        args.root,
        "--out_root",
        args.out_root,
        "--domain_file",
        args.domain_file,
        "--white_list_dir",
        args.white_list_dir,
        "--white_plan",
        args.white_plan,
        "--black_list_dir",
        args.black_list_dir,
        "--black_plan",
        args.black_plan,
        "--domain",
        domain,
        "--task",
        task,
    ]
    if args.ignore_white_list:
        cmd.append("--ignore_white_list")
    if args.ignore_black_list:
        cmd.append("--ignore_black_list")

    start = time.time()
    status = "ok"
    error = ""
    returncode = None
    result = {}
    try:
        proc = subprocess.run(
            cmd,
            text=True,
            capture_output=True,
            timeout=args.timeout)
        returncode = proc.returncode
        with open(stdout_file, "w") as f:
            f.write(proc.stdout)
        with open(stderr_file, "w") as f:
            f.write(proc.stderr)
        if proc.returncode == 0:
            lines = [line for line in proc.stdout.splitlines() if line.strip()]
            result = json.loads(lines[-1]) if lines else {}
        else:
            status = "error"
            error = (proc.stderr or proc.stdout).strip().split("\n")[-1]
    except subprocess.TimeoutExpired as exc:
        status = "timeout"
        returncode = "timeout"
        error = "timeout after {}s".format(args.timeout)
        with open(stdout_file, "w") as f:
            f.write(exc.stdout or "")
        with open(stderr_file, "w") as f:
            f.write(exc.stderr or "")

    return {
        "domain": domain,
        "task": task,
        "status": status,
        "returncode": returncode,
        "runtime_sec": result.get("runtime_sec", round(time.time() - start, 3)),
        "plans": result.get("plans", 0),
        "repairs": result.get("repairs", 0),
        "outfile": result.get("outfile", ""),
        "stdout": stdout_file,
        "stderr": stderr_file,
        "error": error,
    }


def write_outputs(args, rows):
    os.makedirs(args.out_root, exist_ok=True)
    fieldnames = [
        "domain",
        "task",
        "status",
        "returncode",
        "runtime_sec",
        "plans",
        "repairs",
        "outfile",
        "stdout",
        "stderr",
        "error",
    ]
    with open(os.path.join(args.out_root, "task-summary.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    by_domain = {}
    for row in rows:
        item = by_domain.setdefault(row["domain"], {
            "domain": row["domain"],
            "tasks": 0,
            "ok": 0,
            "error": 0,
            "timeout": 0,
            "repairs": 0,
            "runtime_sec": 0.0,
        })
        item["tasks"] += 1
        item[row["status"]] += 1
        item["repairs"] += int(row["repairs"])
        item["runtime_sec"] += float(row["runtime_sec"])

    with open(os.path.join(args.out_root, "domain-task-summary.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "domain",
            "tasks",
            "ok",
            "error",
            "timeout",
            "repairs",
            "runtime_sec",
        ])
        writer.writeheader()
        writer.writerows(by_domain.values())

    with open(os.path.join(args.out_root, "task-summary.json"), "w") as f:
        json.dump(rows, f, indent=2)


def parent(args):
    os.makedirs(args.out_root, exist_ok=True)
    jobs = discover_tasks(args)
    rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [
            executor.submit(run_job, args, domain, task)
            for domain, task in jobs]
        for future in as_completed(futures):
            row = future.result()
            rows.append(row)
            print(json.dumps(row), flush=True)

    rows.sort(key=lambda row: (row["domain"], row["task"]))
    write_outputs(args, rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="benchmarks/action")
    parser.add_argument("--out_root", default="results/grounding-repair")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--domain_file", default="domain.pddl")
    parser.add_argument("--white_list_dir", default="white-list")
    parser.add_argument("--white_plan", default="val-plan")
    parser.add_argument("--black_list_dir", default="black-list")
    parser.add_argument("--black_plan", default="inval-plan")
    parser.add_argument("--ignore_white_list", action="store_true")
    parser.add_argument("--ignore_black_list", action="store_true")
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--domain")
    parser.add_argument("--task")
    args = parser.parse_args()

    if args.child:
        child(args)
    else:
        parent(args)


if __name__ == "__main__":
    main()
