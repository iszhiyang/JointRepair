# Error Count Experiment

This experiment varies the number of action-model and grounding errors while
holding the trusted planning settings fixed. All variants are nested subsets
of the independently audited errors in `benchmarks/mixed`.

The matrix is:

| Action errors per domain | Grounding errors per domain |
|---:|---:|
| 1 | 2, 5, 10, 15, 20 |
| 2 | 2, 5, 10, 15, 20 |
| 4 | 2, 5, 10, 15, 20 |
| 6 | 2, 5, 10, 15, 20 |

All final variants retain the same 5 domains, 10 source problems per domain,
trusted domains, trusted problems, and trusted positive plans. Grounding-error
sets are nested (`G2 subset G5 subset G10 subset G15 subset G20`), as are
action-error sets (`A1 subset A2 subset A4 subset A6`). The `(2, 10)` cell
reproduces the corruption
cardinality of
the main mixed benchmark.

Additional action errors in `A4` and `A6` are sampled from the same trusted
domains and positive-plan traces. They are accepted incrementally only after
positive- or negative-witness validation and a leave-one-error-out exposure
test. Grounding levels above ten are built by adding further independently
witnessed errors to selected tasks; a task may contain multiple grounding
errors. Five domains provide pools of six action errors and twenty grounding
errors and form the matched subset used in all twenty cells.

Each edit must be observable when admitted to its component pool. At high
combined error densities, previously admitted witnesses can mask one another.
The ablation retains these combinations and records the number of jointly
masked edits instead of selecting different domains for different cells.

The submitted `data/` directory contains the finalized and audited variants.
Dataset-generation code and temporary Fast Downward artifacts are intentionally
excluded. The retained variants can be checked without regenerating them:

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. \
python3 error_count_experiment/audit_benchmark.py error_count_experiment/data
```

## Run

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. \
python3 error_count_experiment/run_experiment.py \
  --data error_count_experiment/data \
  --output error_count_experiment/results \
  --workers 4 --domain-workers 2 \
  --timeout 300 --hash-seed 0

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. \
python3 error_count_experiment/report.py error_count_experiment/results \
  --data error_count_experiment/data
```

Methods are reported as `ActionRepair`, `GroundingRepair`, and `JointRepair`.

The run command uses four concurrent variants and two domain workers per
variant, for a peak of eight repair subprocesses.
