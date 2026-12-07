# Component-Isolated Mixed Repair Benchmark

This benchmark contains mixed action-model and grounding corruptions generated
from solved tasks in the original planning benchmarks.

## Composition

- 20 distinct STRIPS domains.
- 10 distinct source problems per domain (200 tasks total).
- 2 shared action-model errors per domain (40 unique action errors).
- 1 task-specific grounding error per task (200 grounding errors).
- 200 trusted positive plans and 55 flawed-setting negative plans.
- No source problem is reused within the benchmark.

The grounding errors cover missing/extra initial facts and missing/extra goal
facts. The action errors cover adding/deleting preconditions and adding/deleting
positive or negative effects.

## Acceptance Criteria

Candidate edits are sampled from positive-plan execution traces and accepted
incrementally. An edit is retained only when it has a positive or negative plan
witness. Positive plans must be valid in the trusted setting. Negative plans
must be valid in the flawed setting and invalid in the trusted setting.

Every accepted edit passes a leave-one-out witness check. Grounding witnesses
are additionally required to remain valid with the trusted domain as well as in
the final mixed setting, so an action error cannot masquerade as the witness for
a grounding error. A missing-goal negative witness must fail the trusted task at
the final goal rather than at an earlier action.

These checks establish observability and component isolation. They do not
guarantee unique diagnosis: a repair algorithm may find a different edit set
that is also consistent with all supplied plans. Exact-edit precision and recall
must therefore be reported separately from evidence-consistency success.

## Audit Artifacts

- `DATASET.json`: aggregate and per-domain composition.
- `PROVENANCE.json`: source pools and excluded-domain reasons.
- `PLAN_AUDIT.json`: trusted/flawed plan-validation audit.
- `COMPONENT_AUDIT.json`: component-isolation and index audit.

Both audit reports must have `ok: true` and `failure_count: 0`.

## Evaluation

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. python3 \
  evaluation/evaluate_three_methods.py benchmarks/mixed \
  --output results/mixed-evaluation --workers 8 --timeout 300
```

Fast Downward generation used 8 workers and a 900-second timeout per planner
call. The generation seed and source-pool provenance are recorded by the dataset
generation artifacts.
