from hitter.memhitter import *
from hitter.maxsat import *
from model.domain import *
from model.plan import *
from repairer.conflicts import register_repair

import logging


class Repairer:
    def __init__(self,
                 domain: Domain,
                 instances: List[Tuple[Task, List[Plan]]]):
        configure_task_repair_names(instances)
        # initialize the plans
        for instance in instances:
            task, plans = instance
            for plan in plans:
                plan._var_mapping = []
                plan.compute_subs(domain, task)
        _repair_to_idx = {}
        _idx_to_repair = {}
        # hitter = Hitter()
        hitter = MaxSATHitter()
        cached_confs = []
        cached_conflicts = []
        cached = []
        while True:
            candidate = hitter.top()
            candidate = set(_idx_to_repair[x] for x in candidate)
            logging.debug("printing candidate repairs:")
            for c in candidate:
                msg = str(c) + "({})".format(_repair_to_idx[c])
                logging.debug(msg)
            logging.debug("end printing candidate")
            # for e in cached:
            #     if candidate == e:
            #         print("error")
            # cached.append(candidate)
            domain.repairs = candidate
            domain.update()
            repaired = True
            added_conflict = False
            # confs = set()
            for instance in instances:
                task, plans = instance
                context = positive_plan_context(plans, domain, task)
                positive_failed = False
                ordered_plans = sorted(
                    enumerate(plans),
                    key=lambda item: isinstance(item[1], NegativePlan))
                for i, plan in ordered_plans:
                    if isinstance(plan, NegativePlan) and positive_failed:
                        continue
                    logging.debug("conflict for the {}th plan".format(i))
                    succeed = plan.execute(domain, task)
                    if not succeed:
                        repaired = False
                        if not isinstance(plan, NegativePlan):
                            positive_failed = True
                        if isinstance(plan, NegativePlan):
                            conf = plan.compute_conflict(domain, task, context)
                        else:
                            conf = plan.compute_conflict(domain)
                        # confs.add(tuple(conf))
                        # cached_confs.append(conf)
                        if len(conf) == 0:
                            logging.debug(
                                "empty conflict for the {}th plan".format(i))
                            continue
                        conflict = []
                        for r in sorted(conf, key=repair_sort_key):
                            register_repair(
                                hitter, r, _repair_to_idx, _idx_to_repair,
                                domain)
                            if r.condition:
                                conflict.append(-_repair_to_idx[r])
                            else:
                                conflict.append(_repair_to_idx[r])
                            msg = str(r) + " condition: {} -- {}".format(
                                    r.condition, _repair_to_idx[r])
                            logging.debug(msg)
                        hitter.add_conflict(conflict)
                        added_conflict = True
                        # cached_conflicts.append(conflict)
                    logging.debug("end conflict for the {}th plan".format(i))
            if repaired:
                self._repairs = candidate
                break
            if not added_conflict:
                raise MaxSATNoSolutionError(
                    "No action repair conflict can be generated in the "
                    "supported repair language")

    def print_repairs(self):
        for r in self._repairs:
            print(str(r))

    def write(self, outfile):
        with open(outfile, "w") as f:
            for r in sorted(self._repairs, key=repair_sort_key):
                f.write(str(r) + "\n")
