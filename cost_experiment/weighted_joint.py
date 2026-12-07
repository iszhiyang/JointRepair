"""JointRepairer variant that changes only the soft MaxSAT costs."""

from repairer.joint import JointRepairer


class WeightedJointRepairer(JointRepairer):
    """Reuse the production Joint algorithm with configurable repair costs."""

    def __init__(self, domain, instances, integer_cost, reported_cost):
        self.integer_cost = integer_cost
        self.reported_cost = reported_cost
        super().__init__(domain, instances)
        self._repair_costs = {
            repair: float(self.reported_cost(repair))
            for repair in self._repairs}
        self.total_cost = sum(self._repair_costs.values())

    def _repair_weight(self, repair):
        return self.integer_cost(repair)
