# Cost Experiment

This experiment evaluates alternative costs for action-model edits in
JointRepair on the formal Mixed benchmark. Grounding edits always have unit
cost.

## Configurations

The fixed-cost sweep uses

```text
lambda = 0.25, 0.5, 1, 2, 5, 10, 15, 20
```

with `c_grounding = 1` and `c_action = lambda`.

The scope-aware configurations use

```text
c_action = 1 + alpha * log(1 + N_affected)
```

where `N_affected` is the number of distinct `(task, grounded action)`
instances of the edited action schema in the supplied evidence plans.

The optional oracle configuration uses injected source labels only as a
diagnostic upper bound and is not a deployable method.

## Run

One invocation evaluates every configuration on all 20 Mixed domain groups:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. \
python3 cost_experiment/run_mixed_cost_sweep.py benchmarks/mixed \
  --configs cost_experiment/configs \
  --output /tmp/joint-cost-repeat \
  --workers 8 \
  --timeout 300 \
  --hash-seed 0
```

Add `--include-oracle` only for the diagnostic oracle run.

## Archived results

`results/repeat-0` through `results/repeat-4` are five complete fixed-seed
repetitions. `results/timeout-reruns-900s` contains supplementary reruns of
selected 300-second timeouts.

Each repeat contains:

```text
results.json       complete per-domain records
per-domain.csv     flattened domain/configuration records
summary.json       aggregate metrics
summary.csv        aggregate metrics
run-config.json    benchmark, seed, timeout, and configuration record
```
