"""Cost-model construction and structural repair-scope calculation."""

import math
from fractions import Fraction
from pathlib import Path

from model.repair import RepairEffs, RepairPrec


def is_action_repair(repair):
    return isinstance(repair, (RepairPrec, RepairEffs))


def plan_actions(plan_file):
    actions = []
    for raw in Path(plan_file).read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if ":" in line and line.split(":", 1)[0].strip().replace(".", "").isdigit():
            line = line.split(":", 1)[1].strip()
        line = line.split(";", 1)[0].strip()
        if line.startswith("(") and ")" in line:
            tokens = line[1:line.index(")")].split()
            if tokens:
                actions.append((tokens[0].lower(), tuple(token.lower() for token in tokens[1:])))
    return actions


def grounded_action_scope(case_dir):
    """Count unique held-out grounded instances for every action schema."""
    instances = {}
    heldout = Path(case_dir) / "heldout"
    if not heldout.exists():
        return {}
    for sibling in sorted(path for path in heldout.iterdir() if path.is_dir()):
        for action, arguments in plan_actions(sibling / "plan"):
            instances.setdefault(action, set()).add((sibling.name, arguments))
    return {action: len(values) for action, values in instances.items()}


def build_cost_model(config, scope, true_components):
    """Return integer MaxSAT weights and costs in original reporting units."""
    kind = config["kind"]
    if kind == "fixed":
        value = Fraction(str(config["lambda"]))
        denominator = value.denominator

        def reported(repair):
            return float(value) if is_action_repair(repair) else 1.0

        def integer(repair):
            return value.numerator if is_action_repair(repair) else denominator

        return integer, reported

    if kind == "scope":
        alpha = float(config.get("alpha", 1.0))
        scale = int(config.get("integer_scale", 1000))

        def reported(repair):
            if not is_action_repair(repair):
                return 1.0
            affected = scope.get(repair.target.lower(), 0)
            return 1.0 + alpha * math.log1p(affected)

        def integer(repair):
            return max(1, round(scale * reported(repair)))

        return integer, reported

    if kind == "oracle-source":
        penalty = int(config.get("penalty", 100))

        def component(repair):
            return "action" if is_action_repair(repair) else "grounding"

        def reported(repair):
            return 1.0 if component(repair) in true_components else float(penalty)

        def integer(repair):
            return int(reported(repair))

        return integer, reported

    raise ValueError("unknown cost model: {}".format(kind))
