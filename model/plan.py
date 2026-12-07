from itertools import product

from fd.pddl.conditions import Conjunction, Atom
from .domain import *
from .repair import *
from utils import *

from typing import List, Tuple, Set


def applicable(action, state, var_mapping):
    for literal in _precondition_literals(action):
        atom = _ground_atom(literal, var_mapping)
        if not _literal_satisfied(atom, state):
            return atom
    return None


def check_goal(state, goal):
    for atom in _goal_literals(goal):
        if not _literal_satisfied(atom, state):
            return atom
    return None


def next_state(action, var_mapping, current):
    pos_effs, neg_effs = set(), set()
    for eff in action.effects:
        assert (len(eff.parameters) == 0)
        literal = eff.literal
        grounded_paras = tuple(var_mapping[para].name for para in literal.args)
        atom = Atom(literal.predicate, grounded_paras)
        if literal.negated:
            neg_effs.add(atom)
        else:
            pos_effs.add(atom)
    state = current.difference(neg_effs)
    state = state.union(pos_effs)
    return state


def _precondition_literals(action):
    literals = (action.precondition,)
    if isinstance(action.precondition, Conjunction):
        literals = action.precondition.parts
    return [literal for literal in literals if hasattr(literal, "predicate")]


def _ground_atom(literal, var_mapping):
    grounded_paras = tuple(var_mapping[para].name for para in literal.args)
    atom = Atom(literal.predicate, grounded_paras)
    if literal.negated:
        return atom.negate()
    return atom


def _failed_preconditions(action, state, var_mapping):
    failed = []
    for literal in _precondition_literals(action):
        atom = _ground_atom(literal, var_mapping)
        if not _literal_satisfied(atom, state):
            failed.append(atom)
    return failed


def _ground_effect_atoms(action, var_mapping):
    atoms = []
    for eff in action.effects:
        if len(eff.parameters) != 0:
            continue
        atoms.append(_ground_atom(eff.literal, var_mapping))
    return atoms


def _task_target(task: Task):
    return getattr(task, "repair_name", task.name)


def _toggle_candidate(candidate, selected_repairs):
    """Return a literal-like repair relative to the currently selected set."""
    if candidate in selected_repairs:
        return None
    for inverse in candidate.negate():
        if inverse in selected_repairs:
            inverse.condition = True
            return inverse
    return candidate


def _repair_init_to_satisfy_atom(task: Task, atom):
    if atom.negated:
        return RepairInit(_task_target(task), atom.negate(), -1)
    return RepairInit(_task_target(task), atom, 1)


def _repair_init_to_break_atom(task: Task, atom):
    if atom.negated:
        return RepairInit(_task_target(task), atom.negate(), 1)
    return RepairInit(_task_target(task), atom, -1)


def _repairs_to_break_step_preconditions(plan, domain: Domain, task: Task, pos):
    action = domain.get_action(plan.step(pos)[0])
    var_mapping = plan.substitution(pos)[-1]
    conflict = set()
    for literal in _precondition_literals(action):
        if literal.predicate == "=":
            continue
        conflict.add(_repair_init_to_break_atom(
                task,
                _ground_atom(literal, var_mapping)))
    return conflict


def _repairs_to_make_atom_true_at(plan, domain: Domain, task: Task, atom, pos):
    conflict = {_repair_init_to_satisfy_atom(task, atom)}
    for idx in range(pos - 1, -1, -1):
        action = domain.get_action(plan.step(idx)[0])
        var_mapping = plan.substitution(idx)[-1]
        effects = _ground_effect_atoms(action, var_mapping)
        if atom.negate() in effects:
            conflict.update(
                    _repairs_to_break_step_preconditions(
                        plan, domain, task, idx))
            break
        if atom in effects:
            break
    return conflict


def _repairs_to_make_atom_false_at(plan, domain: Domain, task: Task, atom, pos):
    conflict = {_repair_init_to_break_atom(task, atom)}
    for idx in range(pos - 1, -1, -1):
        action = domain.get_action(plan.step(idx)[0])
        var_mapping = plan.substitution(idx)[-1]
        effects = _ground_effect_atoms(action, var_mapping)
        if atom in effects:
            conflict.update(
                    _repairs_to_break_step_preconditions(
                        plan, domain, task, idx))
            break
        if atom.negate() in effects:
            break
    return conflict


def _repairs_to_satisfy_atom_at(plan, domain: Domain, task: Task, atom, pos):
    if atom.negated:
        return _repairs_to_make_atom_false_at(
                plan, domain, task, atom.negate(), pos)
    return _repairs_to_make_atom_true_at(plan, domain, task, atom, pos)


def _repairs_to_break_atom_at(plan, domain: Domain, task: Task, atom, pos):
    if atom.negated:
        return _repairs_to_make_atom_true_at(
                plan, domain, task, atom.negate(), pos)
    return _repairs_to_make_atom_false_at(plan, domain, task, atom, pos)


def _apply_selected_repair_conditions(conflict, selected_repairs):
    """Express candidate edits relative to every currently selected edit."""
    selected_repairs = set(selected_repairs)
    updated = set()
    for candidate in conflict:
        if candidate in selected_repairs:
            continue

        matching = []
        for selected in sorted(selected_repairs, key=repair_sort_key):
            if candidate not in selected.negate():
                continue
            conditional = selected.__class__(
                    selected.target, selected.atom, selected.operation)
            conditional.condition = True
            matching.append(conditional)

        if matching:
            updated.update(matching)
        else:
            updated.add(candidate)
    return updated


def _facts(items):
    return {item for item in items if hasattr(item, "predicate")}


def _goal_literals(goal):
    if isinstance(goal, Conjunction):
        return [lit for lit in goal.parts if hasattr(lit, "predicate")]
    if hasattr(goal, "predicate"):
        return [goal]
    return []


def _literal_satisfied(literal, state):
    if literal.predicate == "=":
        equal = len(literal.args) == 2 and literal.args[0] == literal.args[1]
        return not equal if literal.negated else equal
    if literal.negated:
        return literal.negate() not in state
    return literal in state


def _goal_satisfied(goal, state):
    return all(_literal_satisfied(atom, state)
               for atom in _goal_literals(goal))


def _final_state(plan, domain: Domain, task: Task):
    state = _facts(task.init)
    for pos, step in enumerate(plan._steps):
        action = domain.get_action(step[0])
        var_mapping = plan.substitution(pos)[-1]
        state = next_state(action, var_mapping, state)
    return state


def action_final_state(plan, domain: Domain, task: Task):
    state = _facts(task.init)
    for pos, step in enumerate(plan._steps):
        action = domain.get_action(step[0])
        var_mapping = plan.substitution(pos)[-1]
        if _failed_preconditions(action, state, var_mapping):
            return None
        state = next_state(action, var_mapping, state)
    return state


def action_state_provenance(plan, domain: Domain, task: Task):
    state = _facts(task.init)
    init_carried = set(state)
    generated = set()

    for pos, step in enumerate(plan._steps):
        action = domain.get_action(step[0])
        var_mapping = plan.substitution(pos)[-1]
        if _failed_preconditions(action, state, var_mapping):
            return None

        for atom in _ground_effect_atoms(action, var_mapping):
            if atom.negated:
                fact = atom.negate()
                state.discard(fact)
                init_carried.discard(fact)
                generated.discard(fact)
            else:
                state.add(atom)
                generated.add(atom)

    return state, generated, init_carried


def positive_plan_context(plans, domain: Domain, task: Task):
    provenances = [
            provenance for provenance in (
                action_state_provenance(plan, domain, task)
                for plan in plans
                if (isinstance(plan, PositivePlan)
                    and not isinstance(plan, NegativePlan)))
            if provenance is not None]

    positive_final_states = []
    positive_generated_facts = set()
    positive_init_carried_facts = []

    if len(provenances) > 0:
        final_state, generated, init_carried = provenances[0]
        positive_final_state = set(final_state)
        positive_init_carried = set(init_carried)
        positive_generated_facts = set(generated & final_state)

        for final_state, generated, init_carried in provenances[1:]:
            positive_final_state.intersection_update(final_state)
            positive_init_carried.intersection_update(init_carried)
            positive_generated_facts.intersection_update(generated & final_state)

        positive_final_states = [positive_final_state]
        positive_init_carried_facts = [positive_init_carried]

    return {
        "positive_final_states": positive_final_states,
        "positive_generated_facts": positive_generated_facts,
        "positive_init_carried_facts": positive_init_carried_facts,
    }


def _state_before(plan, domain: Domain, task: Task, target_pos):
    state = _facts(task.init)
    for pos in range(target_pos):
        action = domain.get_action(plan.step(pos)[0])
        var_mapping = plan.substitution(pos)[-1]
        if _failed_preconditions(action, state, var_mapping):
            return None
        state = next_state(action, var_mapping, state)
    return state


def _positive_precondition_conflict(
        plan, domain: Domain, task: Task, atom, pos):
    original_init = _facts(getattr(task, "_init", task.init))
    current_init = _facts(task.init)

    if atom.negated:
        fact = atom.negate()
        if fact in current_init:
            if fact in original_init:
                candidate = RepairInit(_task_target(task), fact, -1)
            else:
                candidate = RepairInit(_task_target(task), fact, 1)
                candidate.condition = True
        else:
            return set()
    elif atom not in current_init:
        if atom not in original_init:
            candidate = RepairInit(_task_target(task), atom, 1)
        else:
            candidate = RepairInit(_task_target(task), atom, -1)
            candidate.condition = True
    else:
        return set()

    def fixes_failed_literal():
        state = _state_before(plan, domain, task, pos)
        return state is not None and _literal_satisfied(atom, state)

    if _validate_candidate(
            plan, domain, task, candidate, fixes_failed_literal):
        return {candidate}
    return set()


def _positive_goal_conflicts(plan, domain: Domain, task: Task):
    state = _final_state(plan, domain, task)
    original_goal = set(_goal_literals(getattr(task, "_goal", task.goal)))
    conflicts = []

    for atom in _goal_literals(task.goal):
        if _literal_satisfied(atom, state):
            continue
        conflict = set()
        if atom in original_goal:
            conflict.add(RepairGoal(_task_target(task), atom, -1))
        else:
            repair = RepairGoal(_task_target(task), atom, 1)
            repair.condition = True
            conflict.add(repair)

        init_candidate = _toggle_candidate(
                _repair_init_to_satisfy_atom(task, atom), task.repairs)
        if init_candidate is not None:
            def init_reaches_goal_atom():
                candidate_state = action_final_state(plan, domain, task)
                return (candidate_state is not None
                        and _literal_satisfied(atom, candidate_state))

            if _validate_candidate(
                    plan, domain, task, init_candidate,
                    init_reaches_goal_atom):
                conflict.add(init_candidate)
        conflicts.append(conflict)
    return conflicts


def _negative_status(plan, domain: Domain, task: Task):
    state = _facts(task.init)
    for pos, step in enumerate(plan._steps):
        action = domain.get_action(step[0])
        var_mapping = plan.substitution(pos)[-1]
        failed = _failed_preconditions(action, state, var_mapping)
        if failed:
            return pos, failed, state
        state = next_state(action, var_mapping, state)
    return len(plan._steps), [], state


def _negative_status_with_provenance(plan, domain: Domain, task: Task):
    state = _facts(task.init)
    init_carried = set(state)
    generated = set()

    for pos, step in enumerate(plan._steps):
        action = domain.get_action(step[0])
        var_mapping = plan.substitution(pos)[-1]
        failed = _failed_preconditions(action, state, var_mapping)
        if failed:
            return pos, failed, state, generated, init_carried

        for atom in _ground_effect_atoms(action, var_mapping):
            if atom.negated:
                fact = atom.negate()
                state.discard(fact)
                init_carried.discard(fact)
                generated.discard(fact)
            else:
                state.add(atom)
                generated.add(atom)

    return len(plan._steps), [], state, generated, init_carried


def _candidate_repairs(task: Task, candidate):
    repairs = set(task.repairs)
    if candidate.condition:
        repairs.discard(candidate)
    else:
        repairs.add(candidate)
    return repairs


def _validate_candidate(plan, domain: Domain, task: Task, candidate, predicate):
    current_repairs = set(task.repairs)
    task.update(_candidate_repairs(task, candidate))
    try:
        return predicate()
    finally:
        task.update(current_repairs)


def _selected_task_repair_removals(plan, domain: Domain, task: Task,
                                   predicate):
    """Return selected task repairs whose removal satisfies predicate."""
    candidates = set()
    for selected in task.repairs:
        if not isinstance(selected, (RepairInit, RepairGoal)):
            continue

        # Use a separate but equal object so the literal can be conditional
        # without mutating the repair stored in the current candidate set.
        candidate = selected.__class__(
                selected.target, selected.atom, selected.operation)
        candidate.condition = True
        if _validate_candidate(plan, domain, task, candidate, predicate):
            candidates.add(candidate)
    return candidates


def _init_candidate_to_break_precondition(task: Task, atom):
    original_init = _facts(getattr(task, "_init", task.init))
    current_init = _facts(task.init)

    if atom.negated:
        fact = atom.negate()
        if fact not in original_init and fact not in current_init:
            return RepairInit(_task_target(task), fact, 1)
        if fact in original_init and fact not in current_init:
            repair = RepairInit(_task_target(task), fact, -1)
            repair.condition = True
            return repair
        return None

    if atom in original_init and atom in current_init:
        return RepairInit(_task_target(task), atom, -1)
    if atom not in original_init and atom in current_init:
        repair = RepairInit(_task_target(task), atom, 1)
        repair.condition = True
        return repair
    return None


def _objects_for_type(domain: Domain, task: Task, type_name):
    objects = list(task.objects) + list(domain.constants)
    type_by_name = {type_.name: type_ for type_ in domain.types}
    result = []
    for obj in objects:
        if type_name == "object":
            result.append(obj)
            continue
        if obj.type == type_name:
            result.append(obj)
            continue
        obj_type = type_by_name.get(obj.type)
        if obj_type is not None and type_name in obj_type.supertype_names:
            result.append(obj)
    return result


def _legal_ground_facts(domain: Domain, task: Task):
    for predicate in domain.predicates:
        if predicate.name == "=":
            continue
        choices = [
                _objects_for_type(domain, task, arg.type)
                for arg in predicate.arguments]
        if any(len(choice) == 0 for choice in choices):
            continue
        for args in product(*choices):
            yield Atom(predicate.name, tuple(obj.name for obj in args))


def _context_goal_candidates(context, current_goal, final_state):
    if context is None:
        return None
    positive_states = context.get("positive_final_states", [])
    if len(positive_states) == 0:
        return None

    candidates = set(positive_states[0])
    for state in positive_states[1:]:
        candidates.intersection_update(state)
    candidates = candidates - final_state
    candidates = candidates - current_goal

    return candidates


def _negative_goal_conflict(plan, domain: Domain, task: Task, context=None):
    current_goal = set(_goal_literals(task.goal))
    original_goal = set(_goal_literals(getattr(task, "_goal", task.goal)))
    _, _, final_state, generated, init_carried = _negative_status_with_provenance(
            plan, domain, task)
    conflict = set()

    def valid():
        actual_pos, _, state = _negative_status(plan, domain, task)
        return (actual_pos == len(plan._steps)
                and not _goal_satisfied(task.goal, state))

    # Provenance-based candidates below are an optimization, not a complete
    # account of repairs selected in earlier iterations. A selected task
    # repair can be responsible for making the negative plan satisfy its goal
    # even when its fact is absent from positive_generated_facts. Test every
    # selected task repair directly before applying provenance filters.
    conflict.update(_selected_task_repair_removals(
            plan, domain, task, valid))

    candidates = _context_goal_candidates(context, current_goal, final_state)
    if candidates is None:
        candidates = {
                fact for fact in _legal_ground_facts(domain, task)
                if fact not in final_state and fact not in current_goal}
    for fact in candidates:
        if fact in original_goal:
            repair = RepairGoal(_task_target(task), fact, -1)
            repair.condition = True
        else:
            repair = RepairGoal(_task_target(task), fact, 1)

        if _validate_candidate(plan, domain, task, repair, valid):
            conflict.add(repair)

    if context is not None and context.get("positive_final_states", []):
        positive_generated = set(context.get("positive_generated_facts", set()))
        init_candidates = init_carried & positive_generated
    else:
        init_candidates = init_carried
    for fact in init_candidates:
        if fact.predicate == "=":
            continue
        repair = RepairInit(_task_target(task), fact, 1)
        if repair in task.repairs:
            repair.condition = True
        else:
            repair = RepairInit(_task_target(task), fact, -1)
        if _validate_candidate(plan, domain, task, repair, valid):
            conflict.add(repair)
    return conflict


def _negative_break_expected_action_conflict(plan, domain: Domain, task: Task):
    if plan._idx >= len(plan._steps):
        return set()

    action = domain.get_action(plan.step(plan._idx)[0])
    var_mapping = plan.substitution(plan._idx)[-1]
    conflict = set()

    for literal in _precondition_literals(action):
        if literal.predicate == "=":
            continue
        candidate = _init_candidate_to_break_precondition(
                task, _ground_atom(literal, var_mapping))
        if candidate is None:
            continue

        def valid():
            actual_pos, _, _ = _negative_status(plan, domain, task)
            return actual_pos == plan._idx

        if _validate_candidate(plan, domain, task, candidate, valid):
            conflict.add(candidate)
    return conflict

def _negative_action_goal_conflict(plan, domain: Domain, task: Task, context=None):
    conflict = set()
    if task is None:
        return conflict

    current_goal = set(_goal_literals(task.goal))
    actual_pos, _, final_state = _negative_status(plan, domain, task)
    if actual_pos != len(plan._steps) or not _goal_satisfied(task.goal, final_state):
        return conflict

    candidates = {
            atom for atom in current_goal
            if atom.predicate != "="
            and _literal_satisfied(atom, final_state)}
    def add_candidate(candidate):
        alternatives = _apply_selected_repair_conditions(
                {candidate}, domain.repairs)
        if not alternatives:
            return
        if any(repair.condition for repair in alternatives):
            conflict.update(alternatives)
            return
        candidate = next(iter(alternatives))

        action = domain.get_action(candidate.target)
        effects = {effect.literal for effect in action.effects}
        if candidate.operation == 1:
            if candidate.atom in effects or candidate.atom.negate() in effects:
                return
        elif candidate.atom not in effects:
            return
        conflict.add(candidate)

    for goal_atom in candidates:
        if goal_atom.negated:
            target = goal_atom.negate()
            missing_effect = target
            existing_effect = target.negate()
        else:
            target = goal_atom
            missing_effect = target.negate()
            existing_effect = target

        for idx in range(len(plan._steps) - 1, -1, -1):
            action = domain.get_action(plan.step(idx)[0])
            var_mapping = plan.substitution(idx)[-1]

            for atom in match_missing_effs(action, var_mapping, missing_effect):
                if atom.predicate == "=":
                    continue
                add_candidate(RepairEffs(action.name, atom, 1))

            existing = match_existing_effs(action, var_mapping, existing_effect)
            for atom in existing:
                if atom.predicate == "=":
                    continue
                add_candidate(RepairEffs(action.name, atom, -1))

            effects = _ground_effect_atoms(action, var_mapping)
            if target in effects or target.negate() in effects:
                break
    return conflict


class Plan:
    def __init__(self, plan_file):
        self._steps: List[Tuple] = []
        self._var_mapping = []
        with open(plan_file, "r") as f:
            for line in f.readlines():
                if not line.strip():
                    continue
                line = line.strip()
                if line[0] == "(" and line[-1] == ")":
                    line = line[1:-1]
                parts = line.split(" ")
                self._steps.append(tuple(parts))
        if self._steps and self._steps[-1][0] == ";":
            self._steps.pop(-1)
        self._succeed = False
        self._pos = None
        self._atom = None

    @property
    def executable(self):
        return self._succeed

    @property
    def position(self):
        return self._pos

    @property
    def atom(self):
        return self._atom
    ## 计算参数的映射
    def compute_subs(self, domain, task):
        for step in self._steps:
            mapping = {}
            action = domain.get_action(step[0])
            for idx, para in enumerate(action.parameters):
                object = task.get_object(step[idx + 1])
                if object is None:
                    object = domain.get_constant(step[idx + 1])
                if object is None:
                    raise KeyError("Undefined object")
                mapping[para.name] = object
            mapping.update([(c.name, c) for c in domain.constants])
            self._var_mapping.append((step[0], mapping))

    def step(self, idx):
        return self._steps[idx]

    def substitution(self, idx):
        return self._var_mapping[idx]

    def execute(self, domain: Domain, task: Task):
        pass

    def compute_conflict(self, domain: Domain):
        pass


class PositivePlan(Plan):
    def __init__(self, plan_file):
        super().__init__(plan_file)

    def execute(self, domain: Domain, task: Task):
        state = set()
        for p in task.init:
            state.add(p)
        for pos, step in enumerate(self._steps):
            action = domain.get_action(step[0])
            var_mapping = self._var_mapping[pos][-1]
            unsat_atom = applicable(action, state, var_mapping)
            if unsat_atom is not None:
                self._succeed = False
                self._pos = pos
                self._atom = unsat_atom
                return False
            state = next_state(action, var_mapping, state)
        unsat_atom = check_goal(state, task.goal)
        if unsat_atom is not None:
            self._succeed = False
            self._pos = len(self._steps)
            self._atom = unsat_atom
            return False
        self._succeed = True
        self._pos = None
        self._atom = None
        return True

    def compute_conflict(self, domain: Domain) -> Set[Repair]:
        conflict = set()
        if self._pos < len(self._steps):
            name = self._steps[self._pos][0]
            action = domain.get_action(name)
            prec = match_existing_prec(
                action,
                self._var_mapping[self._pos][-1],
                self._atom)
            for atom in prec:
                repair = RepairPrec(name, atom, -1)
                conflict.add(repair)
        for idx in range(self._pos - 1, -1, -1):
            name = self._steps[idx][0]
            action = domain.get_action(name)
            current_mapping = self._var_mapping[idx][-1]
            missing = match_missing_effs(
                action,
                self._var_mapping[idx][-1],
                self._atom)
            # TODO: capture the case where a negative effect is added while the same positive effect exists
            for atom in missing:
                if atom.negated:
                    grounding = tuple(current_mapping[arg].name for arg in atom.args)
                    counter_part = Atom(atom.predicate, grounding)
                    existing_positive_effs = match_existing_effs(
                            action, self._var_mapping[idx][-1], counter_part)
                    if len(existing_positive_effs) > 0:
                        continue
                repair = RepairEffs(name, atom, 1)
                conflict.add(repair)
            # if not self._atom.negated:
            existing = match_existing_effs(
                action,
                self._var_mapping[idx][-1],
                self._atom.negate())
            # else:
            #     existing = match_existing_effs(
            #         action,
            #         self._var_mapping[idx][-1],
            #         self._atom)
            if len(existing) > 0:
                for atom in existing:
                    repair = RepairEffs(name, atom, -1)
                    conflict.add(repair)
                break
        return _apply_selected_repair_conditions(
                conflict, domain.repairs)

    def compute_grounding_conflict(self, domain: Domain, task: Task, context=None):
        if self._pos < len(self._steps):
            return _positive_precondition_conflict(
                    self, domain, task, self._atom, self._pos)
        return _positive_goal_conflicts(self, domain, task)


class NegativePlan(PositivePlan):
    def __init__(self, plan_file, idx):
        super().__init__(plan_file)
        self._idx = idx

    def execute(self, domain: Domain, task: Task):
        state = {p for p in task.init}
        for pos, step in enumerate(self._steps):
            if pos > self._idx:
                break
            action = domain.get_action(step[0])
            var_mapping = self._var_mapping[pos][-1]
            unsat_atom = applicable(action, state, var_mapping)
            if unsat_atom is not None:
                if pos != self._idx:
                    self._succeed = False
                    self._pos = pos
                    self._atom = unsat_atom
                    return False
                else:
                    self._succeed = True
                    self._pos = pos
                    self._atom = unsat_atom
                    return True
            else:
                if pos == self._idx:
                    self._pos = None
                    return False
            state = next_state(action, var_mapping, state)
        if self._idx == len(self._steps):
            unsat_atom = check_goal(state, task.goal)
            self._pos = len(self._steps)
            self._atom = unsat_atom
            self._succeed = unsat_atom is not None
            return self._succeed
        return False

    def compute_conflict(self, domain: Domain, task: Task=None, context=None):
        if self._pos is not None and self._pos < self._idx and self._pos < len(self._steps):
            return super().compute_conflict(domain)
        ## 处理动作都能执行但是goal不满足的情况
        if self._pos == len(self._steps):
            return _negative_action_goal_conflict(self, domain, task, context)
        name = self._steps[self._idx][0]
        action = domain.get_action(name)
        conflict = set()
        atoms = match_missing_prec(action, domain)
        for atom in atoms:
            if atom.predicate == "=":
                continue
            repair = RepairPrec(name, atom, 1)
            has_neg_repair = False
            for neg in repair.negate():
                if neg in domain.repairs:
                    neg.condition = True
                    conflict.add(neg)
                    has_neg_repair = True
            if has_neg_repair:
                continue
            conflict.add(repair)
        literals = (action.precondition, )
        if isinstance(action.precondition, Conjunction):
            literals = action.precondition.parts
        for literal in literals:
            var_mapping = self._var_mapping[self._idx][-1]
            grounded_paras = tuple(var_mapping[para].name for para in literal.args)
            target = Atom(literal.predicate, grounded_paras)
            if literal.negated:
                target = target.negate()
            for idx in range(self._idx - 1, -1, -1):
                prev_action = domain.get_action(self._steps[idx][0])
                prev_mapping = self._var_mapping[idx][-1]
                missing = match_missing_effs(
                        prev_action,
                        prev_mapping,
                        target.negate())
                for atom in missing:
                    if atom.predicate == "=":
                        continue
                    if atom.negated and (atom.negate() in set(eff.literal for eff in prev_action.effects)):
                        continue
                    if atom.negated:
                        grounding = tuple(prev_mapping[arg].name for arg in atom.args)
                        counter_part = Atom(atom.predicate, grounding)
                        existing_positive_effs = match_existing_effs(
                            prev_action, prev_mapping, counter_part)
                        if len(existing_positive_effs) > 0:
                            continue
                    repair = RepairEffs(prev_action.name, atom, 1)
                    has_neg_repair = False
                    for neg in repair.negate():
                        if neg in domain.repairs:
                            neg.condition = True
                            conflict.add(neg)
                            has_neg_repair = True
                    if has_neg_repair:
                        continue
                    conflict.add(repair)
                existing = match_existing_effs(
                        prev_action,
                        prev_mapping,
                        target)
                if len(existing) > 0:
                    for atom in existing:
                        if atom.predicate == "=":
                            continue
                        repair = RepairEffs(prev_action.name, atom, -1)
                        has_neg_repair = False
                        for neg in repair.negate():
                            if neg in domain.repairs:
                                neg.condition = True
                                conflict.add(neg)
                                has_neg_repair = True
                        if has_neg_repair:
                            continue
                        conflict.add(repair)
                    break
        return conflict

    def compute_grounding_conflict(self, domain: Domain, task: Task, context=None):
        actual_pos, failed, final_state = _negative_status(self, domain, task)

        if actual_pos < self._idx:
            return _positive_precondition_conflict(
                    self, domain, task, failed[0], actual_pos)

        if actual_pos == self._idx:
            if self._idx < len(self._steps):
                return []
            if not _goal_satisfied(task.goal, final_state):
                return []
            return _negative_goal_conflict(self, domain, task, context)

        return _negative_break_expected_action_conflict(self, domain, task)
