from repairer.joint import JointRepairer
from model.domain import Domain, Task
from model.plan import PositivePlan, NegativePlan
from hitter.maxsat import MaxSATNoSolutionError

import argparse
import logging
import os
import sys


parser = argparse.ArgumentParser()
parser.add_argument(
    "root", type=str,
    help="the root directory of one domain benchmark")
parser.add_argument(
    "--domain_file",
    type=str, default="domain.pddl",
    help="the name of the domain file")
parser.add_argument(
    "--white_list_dir",
    type=str, default="white-list",
    help="the name of the directory containing white list plans")
parser.add_argument(
    "--white_plan",
    type=str, default="val-plan",
    help="the name of each white list plan file")
parser.add_argument(
    "--black_list_dir",
    type=str, default="black-list",
    help="the name of the directory containing black list plans")
parser.add_argument(
    "--black_plan",
    type=str, default="inval-plan",
    help="the name of each black list plan file")
parser.add_argument(
    "--task_name", type=str,
    help="the prefix of the directories containing the tasks")
parser.add_argument(
    "--outfile", type=str, default="joint-repairs",
    help="the output file containing found joint repairs")
parser.add_argument(
    "--ignore_white_list", action="store_true",
    help="ignore white list plans")
parser.add_argument(
    "--ignore_black_list", action="store_true",
    help="ignore black list plans")
parser.add_argument(
    "--log",
    type=str, default="INFO",
    help="level for logging")
args = parser.parse_args()

logging.basicConfig(
    level=getattr(logging, args.log.upper()),
    format="%(asctime)s %(name)-5s %(levelname)-8s %(message)s",
    datefmt="%m-%d %H:%M",
    filename="joint-log",
    filemode="w")


def plan_names(plan_dir, prefix):
    if not os.path.isdir(plan_dir):
        return []
    return sorted(
        name for name in os.listdir(plan_dir)
        if name.startswith(prefix) and "idx" not in name)


if __name__ == "__main__":
    root = args.root
    domain = Domain(os.path.join(root, args.domain_file))

    task_filter = lambda name: (
        os.path.isdir(os.path.join(root, name))
        and os.path.exists(os.path.join(root, name, name + ".pddl")))
    if args.task_name is not None:
        task_filter = lambda name: (
            os.path.isdir(os.path.join(root, name))
            and os.path.exists(os.path.join(root, name, name + ".pddl"))
            and name[:len(args.task_name)] == args.task_name)

    instances = []
    for task_name in sorted(filter(task_filter, os.listdir(root))):
        task_dir = os.path.join(root, task_name)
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

        if len(plans) > 0:
            instances.append((task, plans))

    outfile = os.path.join(root, args.outfile)
    if len(instances) == 0:
        open(outfile, "w").close()
    else:
        try:
            repairer = JointRepairer(domain, instances)
        except MaxSATNoSolutionError as exc:
            print("No repair solution: {}".format(exc), file=sys.stderr)
            sys.exit(2)
        repairer.write(outfile)
