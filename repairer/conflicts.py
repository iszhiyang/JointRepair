"""Shared MaxSAT repair registration and legality constraints."""

from fd.pddl.conditions import Conjunction

from model.repair import RepairEffs, RepairPrec


def _condition_literals(action):
    if isinstance(action.precondition, Conjunction):
        return set(action.precondition.parts)
    return {action.precondition}


def _effect_literals(action):
    return {effect.literal for effect in action.effects}


def _baseline_opposite(domain, repair):
    if repair.operation != 1 or not isinstance(repair, (RepairPrec, RepairEffs)):
        return None
    action = domain._name_to_action[repair.target]
    literals = (_condition_literals(action) if isinstance(repair, RepairPrec)
                else _effect_literals(action))
    if repair.atom.negate() not in literals:
        return None
    return repair.__class__(repair.target, repair.atom.negate(), -1)


def register_repair(hitter, repair, repair_to_idx, idx_to_repair, domain,
                    weight=1):
    """Register one variable and all hard consistency constraints once."""
    if repair in repair_to_idx:
        return repair_to_idx[repair]

    idx = len(repair_to_idx) + 1
    repair_to_idx[repair] = idx
    idx_to_repair[idx] = repair
    hitter.add_conflict([-idx], weight)

    for inverse in repair.negate():
        other = repair_to_idx.get(inverse)
        if other is not None:
            hitter.add_conflict([-idx, -other])

    required_deletion = _baseline_opposite(domain, repair)
    if required_deletion is not None:
        required_idx = register_repair(
                hitter, required_deletion, repair_to_idx, idx_to_repair,
                domain, weight)
        hitter.add_conflict([-idx, required_idx])
    return idx
