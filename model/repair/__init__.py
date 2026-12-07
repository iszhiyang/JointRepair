from fd.pddl.conditions import Conjunction, Atom, NegatedAtom
from fd.pddl.actions import Action
from fd.pddl.conditions import Truth
from fd.pddl.effects import Effect

from typing import Union


def repair_sort_key(repair):
    atom = getattr(repair, "atom", None)
    return (
        repair.__class__.__name__, str(getattr(repair, "target", "")),
        getattr(atom, "predicate", ""), tuple(getattr(atom, "args", ())),
        bool(getattr(atom, "negated", False)),
        int(getattr(repair, "operation", 0)),
    )


def _atom_text(atom):
    return atom.pddl() if hasattr(atom, "pddl") else str(atom)


class Repair:
    def __init__(self,
                 action_name: str,
                 atom: Union[Atom, NegatedAtom],
                 operation: int):
        self._action_name = action_name
        self._atom = atom
        self._operation = operation
        self._condition = False

    def __hash__(self):
        return hash((self._action_name, self._atom, self._operation))

    def __eq__(self, other):
        return (self.__class__ is other.__class__
                and self._action_name == other.target
                and self._atom == other.atom
                and self._operation == other.operation)

    def __repr__(self):
        return str(self)

    def apply(self, action: Action) -> Action:
        pass

    def negate(self):
        pass
    
    @property
    def target(self):
        return self._action_name

    @property
    def atom(self):
        return self._atom

    @property
    def operation(self):
        return self._operation

    @property
    def condition(self):
        return self._condition

    @condition.setter
    def condition(self, value):
        self._condition = value


class RepairPrec(Repair):
    def __init__(self,
                 action_name: str,
                 atom: Union[Atom, NegatedAtom],
                 operation: int):
        super().__init__(action_name, atom, operation)

    def __str__(self):
        # if self._operation == -1:
        #     return "Delete {} from Precondition: {}".format(
        #             self._atom, self._action_name)
        # else:
        #     return "Add {} to Precondition: {}".format(
        #             self._atom, self._action_name)
        component = "precPos"
        if self._atom.negated:
            component = "precNeg"
        paras = [self._action_name, self._atom.predicate, component,
                 str(self._operation), _atom_text(self._atom)]
        msg = ",".join(paras)
        return msg

    def apply(self, action: Action) -> Action:
        literals = (action.precondition,)
        if isinstance(action.precondition, Conjunction):
            literals = action.precondition.parts
        lits = []
        if self._operation == -1:
            lits = [l for l in literals if l != self._atom]
        elif self._operation == 1:
            lits = [l for l in literals]
            lits.append(self._atom)
        prec = Conjunction(lits)
        return Action(self._action_name,
                      action.parameters,
                      action.num_external_parameters,
                      prec, action.effects,
                      action.cost)

    def negate(self):
        repairs = {RepairPrec(self._action_name,
                              self._atom,
                              -1 * self._operation)}
        if self._operation == 1:
            repairs.add(RepairPrec(self._action_name,
                                   self._atom.negate(),
                                   self._operation))
        return repairs


class RepairEffs(Repair):
    def __init__(self,
                 action_name: str,
                 atom: Union[Atom, NegatedAtom],
                 operation: int):
        super().__init__(action_name, atom, operation)

    def __str__(self):
        # if self._operation == -1:
        #     return "Delete {} from Effects: {}".format(
        #             self._atom, self._action_name)
        # else:
        #     return "Add {} to Effects: {}".format(
        #             self._atom, self._action_name)
        component = "effPos"
        if self._atom.negated:
            component = "effNeg"
        paras = [self._action_name, self._atom.predicate, component,
                 str(self._operation), _atom_text(self._atom)]
        msg = ",".join(paras)
        return msg

    def apply(self, action: Action) -> Action:
        effects = []
        effs = action.effects
        if self._operation == -1:
            effects = [e for e in effs if e.literal != self._atom]
        elif self._operation == 1:
            effects = [e for e in effs]
            effects.append(Effect([], Truth(), self._atom))
        return Action(self._action_name,
                      action.parameters,
                      action.num_external_parameters,
                      action.precondition,
                      effects, action.cost)

    def negate(self):
        return {RepairEffs(self._action_name,
                           self._atom,
                           -1 * self._operation),
                RepairEffs(self._action_name,
                           self._atom.negate(),
                           self._operation)}


class RepairInit:
    def __init__(self,
                 task_name: str,
                 atom: Union[Atom, NegatedAtom],
                 operation: int):
        self._task_name = task_name
        self._atom = atom
        self._operation = operation
        self._condition = False

    def __hash__(self):
        return hash((self.__class__,
                     self._task_name,
                     self._atom,
                     self._operation))

    def __eq__(self, other):
        return (self.__class__ is other.__class__
                and self._task_name == other.target
                and self._atom == other.atom
                and self._operation == other.operation)

    def __repr__(self):
        return str(self)

    def __str__(self):
        component = "initPos"
        if self._atom.negated:
            component = "initNeg"
        paras = [self._task_name, self._atom.predicate, component,
                 str(self._operation), _atom_text(self._atom)]
        return ",".join(paras)

    def apply(self, init):
        facts = list(init)
        if self._operation == -1:
            facts = [
                    fact for fact in facts
                    if not hasattr(fact, "predicate") or fact != self._atom]
        elif self._operation == 1 and not any(
                hasattr(fact, "predicate") and fact == self._atom
                for fact in facts):
            facts.append(self._atom)
        return facts

    def negate(self):
        return {RepairInit(self._task_name, self._atom, -1 * self._operation)}

    @property
    def target(self):
        return self._task_name

    @property
    def atom(self):
        return self._atom

    @property
    def operation(self):
        return self._operation

    @property
    def condition(self):
        return self._condition

    @condition.setter
    def condition(self, value):
        self._condition = value


class RepairGoal:
    def __init__(self,
                 task_name: str,
                 atom: Union[Atom, NegatedAtom],
                 operation: int):
        self._task_name = task_name
        self._atom = atom
        self._operation = operation
        self._condition = False

    def __hash__(self):
        return hash((self.__class__,
                     self._task_name,
                     self._atom,
                     self._operation))

    def __eq__(self, other):
        return (self.__class__ is other.__class__
                and self._task_name == other.target
                and self._atom == other.atom
                and self._operation == other.operation)

    def __repr__(self):
        return str(self)

    def __str__(self):
        component = "goalPos"
        if self._atom.negated:
            component = "goalNeg"
        paras = [self._task_name, self._atom.predicate, component,
                 str(self._operation), _atom_text(self._atom)]
        return ",".join(paras)

    def apply(self, goal):
        literals = (goal,)
        if isinstance(goal, Conjunction):
            literals = goal.parts
        lits = []
        if self._operation == -1:
            lits = [
                    lit for lit in literals
                    if not hasattr(lit, "predicate") or lit != self._atom]
        elif self._operation == 1 and not any(
                hasattr(lit, "predicate") and lit == self._atom
                for lit in literals):
            lits = [lit for lit in literals]
            lits.append(self._atom)
        else:
            lits = [lit for lit in literals]
        return Conjunction(lits)

    def negate(self):
        return {RepairGoal(self._task_name, self._atom, -1 * self._operation)}

    @property
    def target(self):
        return self._task_name

    @property
    def atom(self):
        return self._atom

    @property
    def operation(self):
        return self._operation

    @property
    def condition(self):
        return self._condition

    @condition.setter
    def condition(self, value):
        self._condition = value


class RepairObject:
    def __init__(self,
                 task_name: str,
                 object_name: str,
                 type_name: str):
        self._task_name = task_name
        self._object_name = object_name
        self._type_name = type_name
        self._condition = False

    def __hash__(self):
        return hash((self.__class__,
                     self._task_name,
                     self._object_name,
                     self._type_name))

    def __eq__(self, other):
        return (self.__class__ is other.__class__
                and self._task_name == other.target
                and self._object_name == other.object
                and self._type_name == other.type)

    def __repr__(self):
        return str(self)

    def __str__(self):
        paras = [self._task_name, self._object_name, self._type_name, "objectType"]
        return ",".join(paras)

    def apply(self, objects):
        updated = []
        for obj in objects:
            if obj.name == self._object_name:
                updated.append(obj.__class__(obj.name, self._type_name))
            else:
                updated.append(obj)
        return updated

    def negate(self):
        return set()

    @property
    def target(self):
        return self._task_name

    @property
    def object(self):
        return self._object_name

    @property
    def type(self):
        return self._type_name

    @property
    def condition(self):
        return self._condition

    @condition.setter
    def condition(self, value):
        self._condition = value


class RepairSet:
    def __init__(self, repairs):
        self._repairs = set(repairs)
        self._domain_repairs = {
            repair for repair in self._repairs
            if isinstance(repair, (RepairPrec, RepairEffs))
        }
        self._task_repairs = {
            repair for repair in self._repairs
            if isinstance(repair, (RepairInit, RepairGoal, RepairObject))
        }
        self._other_repairs = (
                self._repairs
                - self._domain_repairs
                - self._task_repairs)

    @property
    def repairs(self):
        return self._repairs

    @property
    def domain_repairs(self):
        return self._domain_repairs

    @property
    def task_repairs(self):
        return self._task_repairs

    @property
    def other_repairs(self):
        return self._other_repairs

    def task_repairs_for(self, task):
        task_name = task
        if hasattr(task, "repair_name"):
            task_name = task.repair_name
        elif hasattr(task, "name"):
            task_name = task.name
        return {
            repair for repair in self._task_repairs
            if repair.target == task_name
        }
