from typing import List, Tuple
import logging

from hitter.maxsat import MaxSATHitter, MaxSATNoSolutionError
from model.domain import Domain, Task, configure_task_repair_names
from model.plan import NegativePlan, Plan, positive_plan_context
from model.repair import RepairSet, repair_sort_key
from repairer.conflicts import register_repair


class GroundingRepairer:
    def __init__(self,
                 domain: Domain,
                 instances: List[Tuple[Task, List[Plan]]]):
        self._repairs = set()
        configure_task_repair_names(instances)
        for task, plans in instances:
            self._repairs.update(self._repair_task(domain, task, plans))

    def _repair_task(self, domain: Domain, task: Task, plans: List[Plan]):
        domain.repairs = set()
        domain.update()
        for plan in plans:
            plan._var_mapping = []
            plan.compute_subs(domain, task)

        repair_to_idx = {}
        idx_to_repair = {}
        hitter = MaxSATHitter()

        while True:
            candidate = hitter.top()
            candidate = set(idx_to_repair[x] for x in candidate)
            repair_set = RepairSet(candidate)
            task.update(repair_set.task_repairs_for(task))
            repaired = True
            added_conflict = False
            context = positive_plan_context(plans, domain, task)

            positive_failed = False
            ordered_plans = sorted(
                    enumerate(plans),
                    key=lambda item: isinstance(item[1], NegativePlan))
            for i, plan in ordered_plans:
                if isinstance(plan, NegativePlan) and positive_failed:
                    continue
                logging.debug("grounding conflict for the {}th plan".format(i))
                succeed = plan.execute(domain, task)
                if succeed:
                    logging.debug("end grounding conflict for the {}th plan".format(i))
                    continue

                repaired = False
                if not isinstance(plan, NegativePlan):
                    positive_failed = True
                if not hasattr(plan, "compute_grounding_conflict"):
                    raise TypeError(
                        "GroundingRepairer requires plans with "
                        "compute_grounding_conflict")

                conflicts = plan.compute_grounding_conflict(
                        domain, task, context)
                if isinstance(conflicts, set):
                    conflicts = [conflicts]

                for conf in conflicts:
                    if len(conf) == 0:
                        continue

                    conflict = []
                    for repair in sorted(conf, key=repair_sort_key):
                        register_repair(
                                hitter, repair, repair_to_idx, idx_to_repair,
                                domain)
                        if repair.condition:
                            conflict.append(-repair_to_idx[repair])
                        else:
                            conflict.append(repair_to_idx[repair])
                        logging.debug(
                                "{} condition: {} -- {}".format(
                                    repair, repair.condition, repair_to_idx[repair]))
                    hitter.add_conflict(conflict)
                    added_conflict = True
                logging.debug("end grounding conflict for the {}th plan".format(i))

            if repaired:
                return candidate
            if not added_conflict:
                raise MaxSATNoSolutionError(
                    "No grounding repair conflict can be generated "
                    "for task {}".format(task.name))

    def print_repairs(self):
        for repair in self._repairs:
            print(str(repair))

    def write(self, outfile):
        with open(outfile, "w") as f:
            for repair in sorted(self._repairs, key=repair_sort_key):
                f.write(str(repair) + "\n")
