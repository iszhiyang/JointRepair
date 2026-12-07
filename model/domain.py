from fd.pddl.pddl_file import parse_pddl_file
from fd.pddl.tasks import parse_domain, parse_task
from .repair import RepairInit, RepairGoal, RepairObject, repair_sort_key
from collections import Counter
from pathlib import Path


class Domain:
    def __init__(self, domain_file):
        parsed_file = parse_pddl_file(
            "domain", domain_file)
        (self._domain_name,
         self._domain_requirements,
         self._types, self._constants,
         self._predicates, _,
         self._actions, _) = parse_domain(parsed_file)
        self._constant_dict = {o.name: o for o in self._constants}
        self._repairs = set()
        self._updated_actions = {}
        self._name_to_action = {a.name: a for a in self._actions}
        self._repaired = False

    @property
    def repairs(self):
        return self._repairs

    @repairs.setter
    def repairs(self, value):
        self._repairs = value

    @property
    def constants(self):
        return self._constants

    @property
    def repaired(self):
        return self._repaired

    @repaired.setter
    def repaired(self, value):
        self._repaired = value

    @property
    def predicates(self):
        return self._predicates

    @property
    def types(self):
        return self._types

    def get_action(self, name):
        if name in self._updated_actions:
            return self._updated_actions[name]
        return self._name_to_action[name]

    def get_constant(self, name):
        if name not in self._constant_dict:
            return None
        return self._constant_dict[name]

    def update(self):
        self.clean()
        for repair in sorted(self._repairs, key=repair_sort_key):
            target = repair.target
            if target in self._updated_actions:
                action = self._updated_actions[target]
            else:
                action = self._name_to_action[target]
            updated_action = repair.apply(action)
            self._updated_actions[target] = updated_action

    def clean(self):
        self._updated_actions = {}


class Task:
    def __init__(self, task_file):
        self._source_path = Path(task_file)
        parsed_file = parse_pddl_file(
            "task", task_file)
        (self._task_name, self._task_domain_name,
         self._task_requirements, self._objects,
         self._init, self._goal, _) = parse_task(parsed_file)
        self._repair_name = self._task_name
        self._obj_dict = {o.name: o for o in self._objects}
        self._repairs = set()
        self._updated_objects = None
        self._updated_obj_dict = None
        self._updated_init = None
        self._updated_goal = None

    def get_object(self, name):
        obj_dict = self._obj_dict
        if self._updated_obj_dict is not None:
            obj_dict = self._updated_obj_dict
        if name not in obj_dict:
            return None
        return obj_dict[name]

    def update(self, repairs):
        self.clean()
        self._repairs = set(repairs)
        objects = self._objects
        init = self._init
        goal = self._goal
        for repair in sorted(self._repairs, key=repair_sort_key):
            if repair.target != self._repair_name:
                continue
            if isinstance(repair, RepairObject):
                objects = repair.apply(objects)
            elif isinstance(repair, RepairInit):
                init = repair.apply(init)
            elif isinstance(repair, RepairGoal):
                goal = repair.apply(goal)
        self._updated_objects = objects
        self._updated_obj_dict = {o.name: o for o in objects}
        self._updated_init = init
        self._updated_goal = goal

    def clean(self):
        self._repairs = set()
        self._updated_objects = None
        self._updated_obj_dict = None
        self._updated_init = None
        self._updated_goal = None

    @property
    def name(self):
        return self._task_name

    @property
    def repair_name(self):
        return self._repair_name

    @property
    def source_path(self):
        return self._source_path

    def set_repair_name(self, name):
        self._repair_name = name

    @property
    def repairs(self):
        return self._repairs

    @property
    def init(self):
        if self._updated_init is not None:
            return self._updated_init
        return self._init

    @property
    def goal(self):
        if self._updated_goal is not None:
            return self._updated_goal
        return self._goal

    @property
    def objects(self):
        if self._updated_objects is not None:
            return self._updated_objects
        return self._objects


def configure_task_repair_names(instances):
    """Assign stable unique repair targets without changing PDDL task names."""
    tasks = []
    seen = set()
    for task, _ in instances:
        if id(task) not in seen:
            tasks.append(task)
            seen.add(id(task))

    counts = Counter(task.name for task in tasks)
    used = set()
    for index, task in enumerate(tasks):
        candidate = task.name
        if counts[task.name] > 1:
            candidate = task.source_path.parent.name or task.source_path.stem
        base = candidate
        suffix = 2
        while candidate in used:
            candidate = "{}#{}".format(base, suffix)
            suffix += 1
        task.set_repair_name(candidate)
        used.add(candidate)
