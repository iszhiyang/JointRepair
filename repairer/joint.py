from typing import List, Tuple
import logging

from hitter.maxsat import MaxSATHitter, MaxSATNoSolutionError
from model.domain import Domain, Task, configure_task_repair_names
from model.plan import Plan, NegativePlan, positive_plan_context
from model.repair import RepairSet, repair_sort_key
from repairer.conflicts import register_repair


class JointRepairer:
    def __init__(self,
                 domain: Domain,
                 instances: List[Tuple[Task, List[Plan]]]):
        self.domain = domain
        self.instances = instances
        configure_task_repair_names(instances)

        for problem, plans in instances:
            for plan in plans:
                plan._var_mapping = []
                plan.compute_subs(domain, problem)

        repair_to_idx = {}
        idx_to_repair = {}
        hitter = MaxSATHitter()

        while True:
            candidate = hitter.top()
            candidate = set(idx_to_repair[idx] for idx in candidate)
            repair_set = RepairSet(candidate)

            self.domain.repairs = repair_set.domain_repairs
            self.domain.update()
            for task, _ in self.instances:
                task.update(repair_set.task_repairs_for(task))

            repaired = True
            added_conflict = False
            for task, plans in self.instances:
                context = positive_plan_context(plans, self.domain, task)
                positive_failed = False

                ## 针对每个plan计算grounding repair conflict，domain repair conflict，最后合并成一个conflict
                ordered_plans = sorted(
                        enumerate(plans),
                        key=lambda item: isinstance(item[1], NegativePlan))
                for index, plan in ordered_plans:
                    if isinstance(plan, NegativePlan) and positive_failed:
                        continue
                    logging.debug(
                        "joint conflict for task %s, plan %d",
                        task.name, index)
                    if plan.execute(self.domain, task):
                        continue

                    repaired = False
                    if not isinstance(plan, NegativePlan):
                        positive_failed = True
                    if isinstance(plan, NegativePlan):
                        domain_conflict = set(
                            plan.compute_conflict(self.domain, task, context))
                    else:
                        domain_conflict = set(plan.compute_conflict(self.domain))
                    grounding_conflicts = plan.compute_grounding_conflict(
                        self.domain, task, context)
                    if isinstance(grounding_conflicts, set):
                        grounding_conflicts = [grounding_conflicts]
                    if not grounding_conflicts:
                        grounding_conflicts = [set()]
                    elif len(grounding_conflicts) > 1:
                        # Domain conflicts are generated for one failed
                        # literal at a time, so keep the joint alternatives
                        # at the same granularity.
                        grounding_conflicts = grounding_conflicts[:1]

                    for grounding_conflict in grounding_conflicts:
                        conflict = domain_conflict | set(grounding_conflict)
                        if not conflict:
                            continue
                        self._add_conflict(
                            hitter,
                            conflict,
                            repair_to_idx,
                            idx_to_repair,
                            self.domain)
                        added_conflict = True

            if repaired:
                self._repairs = candidate
                break
            if not added_conflict:
                raise MaxSATNoSolutionError(
                        "No joint repair conflict can be generated in the "
                        "supported repair language")

    @staticmethod
    def _repair_weight(repair):
        return 1

    def _add_conflict(self,
                      hitter,
                      repairs,
                      repair_to_idx,
                      idx_to_repair,
                      domain):
        conflict = []
        for repair in sorted(repairs, key=repair_sort_key):
            weight = int(self._repair_weight(repair))
            if weight <= 0:
                raise ValueError("MaxSAT repair weight must be positive")
            register_repair(
                    hitter, repair, repair_to_idx, idx_to_repair, domain,
                    weight=weight)
            idx = repair_to_idx[repair]
            conflict.append(-idx if repair.condition else idx)
        hitter.add_conflict(conflict)

    def print_repairs(self):
        for repair in self._repairs:
            print(str(repair))

    def write(self, outfile):
        with open(outfile, "w") as f:
            for repair in sorted(self._repairs, key=repair_sort_key):
                f.write(str(repair) + "\n")
