<div align="center">

# 🔧 JointRepair

### Is Action Repair Enough for Embodied Planning?<br/>Joint Grounding–Action Repair from Plan Evidence

*Repair errors in reusable PDDL action schemas **and** task-specific groundings jointly, from plan evidence, with conflict-guided weighted MaxSAT.*

[![Python 3.8](https://img.shields.io/badge/python-3.8-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PySAT](https://img.shields.io/badge/solver-PySAT%201.9-orange)](https://pysathq.github.io/)
[![PDDL](https://img.shields.io/badge/planning-PDDL-6f42c1)](https://planning.wiki/)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue.svg)](LICENSE)

[Overview](#-overview) •
[Example](#-a-motivating-example) •
[Method](#-method) •
[Results](#-results) •
[Quick start](#-quick-start) •
[Benchmarks](#-benchmarks) •
[Layout](#-repository-layout)

</div>

---

## ✨ Overview

Embodied planning systems turn perceptual observations and task instructions
into robot behavior through **symbolic grounding** and **reasoning**. A
common neuro-symbolic pipeline grounds observations and instructions into a
PDDL problem (initial state and goal), then plans over a reusable PDDL domain
(action schemas). The domain and problem together form the agent's
**symbolic world model**.

Existing action-repair methods revise flawed action schemas from plan
evidence, but they assume the grounding is error-free. In robotics, with noisy
perception and ambiguous language, that assumption is hard to satisfy. When
grounding errors are left out of the repair space, action repair either fails
to explain the evidence or changes shared action rules to compensate for
task-local mistakes.

This repository implements three repair methods over a shared
conflict-guided framework:

| Method | What it edits | Scope |
|:--|:--|:--|
| 🛠️ **ActionRepair** | Action preconditions and effects (`pre+`, `pre-`, `eff+`, `eff-`) | Shared across every task in a domain |
| 📍 **GroundingRepair** | Initial-state and goal atoms (`init`, `goal`) | Specific to one task |
| 🔗 **JointRepair** | Both of the above | One minimum-cost problem over both repair spaces |

Given **positive plans** (which must solve their task) and **negative plans**
annotated with their expected failure point, together the **plan
evidence**, each method searches for a minimum-cost set of edits, under a
given edit-cost model, that makes every task consistent with the evidence.

### 🤖 Motivation

A central challenge in **agentic robotics** is enabling robots to improve
their understanding of the world through experience. Joint grounding–action
repair offers one mechanism for this: given plan evidence, it identifies edits
to both the action model and the grounded task that make an agent's symbolic
world model consistent with observed successes and failures. Integrated into a
robot's perceive–plan–act loop, such repair could support agents that correct
their own world models over time, a step toward **self-improving robotic
agents**.

## 🧱 A motivating example

Consider a blocks-world robot whose `grasp` action **should** require that
the target block is clear.

| | Plan evidence 1 | Plan evidence 2 |
|:--|:--|:--|
| **Flaw** | 🛠️ Action: `grasp` is missing the precondition *target is clear* | 📍 Grounding: perception wrongly reports *A is not clear* |
| **What happens** | The planner accepts *grasp B* while A is on top of B; execution fails | The planner rejects *grasp A*, but the grasp succeeds in execution |
| **What action-only repair does** | ➕ Adds *target is clear* to `grasp` | ➖ Removes *target is clear* from `grasp` |

The two pieces of evidence demand **contradictory edits to the same shared
rule**, so action-only repair cannot explain both. JointRepair adds the
missing precondition for evidence 1 **and** corrects the grounded fact
*A is clear* for evidence 2, which explains both without contradiction.

> [!IMPORTANT]
> **Action-only repair is insufficient** (Theorem 1 in the paper): there are
> instances with both an action flaw and a grounding flaw for which an
> evidence-consistent joint repair exists, but no evidence-consistent
> action-only repair does. A shared action edit cannot distinguish
> task-local grounding errors.

## 🧠 Method

All three methods use the same **conflict-guided** loop; only the candidate
repair universe and the conflict generator differ.

```mermaid
flowchart LR
    subgraph E["Plan evidence"]
        P["✅ Positive plans<br/>white-list/"]
        N["❌ Negative plans + .idx<br/>black-list/"]
    end
    H{{"MinCostHit<br/>weighted MaxSAT"}} -->|"candidate repair δ"| V["Validate δ by<br/>replaying all plans"]
    E --> V
    V -->|"no violations"| R["✅ Return minimum-cost repair<br/>🛠️ action edits + 📍 grounding edits"]
    V -->|"violation witnesses"| C["Generate conflicts<br/>action ∪ grounding alternatives"]
    C -->|"add conflicts"| H
```

1. **MinCostHit** picks a minimum-cost candidate repair that satisfies every
   conflict learned so far (weighted MaxSAT via PySAT).
2. **Validation** applies the repair and replays every positive and negative
   plan, collecting violation witnesses.
3. **Conflict generation** turns each witness into a constraint: "if these
   repairs are kept, at least one of these alternatives must be chosen."
   For JointRepair, the alternatives combine action edits (preconditions,
   supporting effects) and grounding edits (persistent initial-state or goal
   atoms) for the same witness.

Under exact MaxSAT and exact validation, the loop terminates and returns a
**minimum-cost evidence-consistent repair**, or reports that none exists in
the chosen repair space. Deciding whether a repair within a given edit budget
exists is NP-complete for action-only, grounding-only, and joint repair.

## 📈 Results

### Repair-space comparison

Unit edit costs, five fixed-seed runs per configuration, 300-second timeout
per domain group. *Repaired* counts domain groups for which every run returns
an evidence-consistent model. *Precision* and *recall* measure exact recovery
of the injected errors.

| Setting | Method | Repaired | Edits | Correct | Precision | Recall |
|:--|:--|:--:|--:|--:|--:|--:|
| **Action-only** (76 errors) | ActionRepair | **15/15** | 41 | 26 | 63.41% | 34.21% |
| | GroundingRepair | 1/15 | 150 | 0 | 0.00% | 0.00% |
| | JointRepair | **15/15** | 41 | 26 | 63.41% | 34.21% |
| **Grounding-only** (313 errors) | ActionRepair | 0/24 | 0 | 0 | – | 0.00% |
| | GroundingRepair | **24/24** | 303 | 198 | 65.35% | 63.26% |
| | JointRepair | **24/24** | 265 | 99 | 37.36% | 31.63% |
| **Mixed** (240 errors) | ActionRepair | 1/20 | 10 | 2 | 20.00% | 0.83% |
| | GroundingRepair | 0/20 | 0 | 0 | – | 0.00% |
| | JointRepair | **20/20** | 208 | 94 | 45.19% | 39.17% |

- 🔁 **The two repair spaces are complementary.** Each restricted method
  succeeds only when its assumption holds.
- 🔗 **Joint repair is necessary under mixed flaws.** 19 of the 20 mixed
  groups can be repaired only when both edit types are available. Mean
  JointRepair runtime is 1.73 s per mixed domain group.
- ⚖️ **A larger repair space brings attribution ambiguity.** Under unit costs,
  one shared action edit can replace several grounding edits and still fit
  the evidence.

### Sensitivity to repair costs

Grounding edits cost 1. Action edits cost either a fixed `λ`, or a
scope-aware `1 + α·log(1 + N_affected)`, where `N_affected` is the number of
grounded action instances an edit affects. Selected configurations on the
mixed benchmark:

| Cost scheme | Solved | Overall P / R | Action P / R | Grounding P / R |
|:--|:--:|:--:|:--:|:--:|
| Fixed, λ = 0.25 | 85% | 16.32 / 12.92 | 14.29 / 47.50 | 21.05 / 6.00 |
| Fixed, λ = 1 (unit) | 100% | 45.19 / 39.17 | 25.00 / 52.50 | 58.87 / 36.50 |
| Fixed, λ = 10 | 100% | 67.97 / **65.42** | 63.64 / 52.50 | 68.69 / **68.00** |
| Scope-aware, α = 1 | 95% | **69.86** / 63.75 | **70.97** / 55.00 | **69.68** / 65.50 |

The **repair space** determines which inconsistencies can be resolved; the
**repair costs** determine which explanation is preferred when several fit
the evidence. Cheap action edits cause poor attribution, while moderate
penalties on broad action edits improve exact recovery. The full sweep is in
[`cost_experiment/`](cost_experiment/).

## 🚀 Quick start

### 1. Set up the environment

The archived experiments used **Python 3.8** and **PySAT 1.9.dev5**.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export PYTHONPATH=.
export PYTHONDONTWRITEBYTECODE=1
```

> [!NOTE]
> The repair algorithms use the bundled `fd/` parser, so **no Fast Downward
> installation is required**. Dataset-generation code and its external planner
> dependencies are not part of this release.

### 2. Repair one domain group

```bash
# 🛠️ ActionRepair
PYTHONHASHSEED=0 timeout 300s \
python3 main.py <domain-group> \
  --domain_file <flawed-domain-file> \
  --outfile /tmp/action.repairs

# 📍 GroundingRepair
PYTHONHASHSEED=0 timeout 300s \
python3 grounding-main.py <domain-group> \
  --domain_file <flawed-domain-file> \
  --outfile /tmp/grounding.repairs

# 🔗 JointRepair
PYTHONHASHSEED=0 timeout 300s \
python3 joint-main.py <domain-group> \
  --domain_file <flawed-domain-file> \
  --outfile /tmp/joint.repairs
```

| Benchmark | `<flawed-domain-file>` |
|:--|:--|
| `benchmarks/action` | `domain-modified.pddl` |
| `benchmarks/grounding` | `domain.pddl` |
| `benchmarks/mixed` | `domain.pddl` |

> [!TIP]
> These commands use the same seed and 300-second per-domain timeout as the
> archived experiments. Independent domain groups can run in parallel with up
> to eight workers. Use `--domain_file`, `--white_list_dir`,
> `--black_list_dir`, and the other options when a benchmark uses non-default
> names.

## 📂 Evidence format

Each domain group has the following structure:

```text
<domain-group>/
├── domain.pddl
└── <task-name>/
    ├── <task-name>.pddl
    ├── white-list/            ✅ positive plans
    │   ├── val-plan
    │   └── val-plan.1
    └── black-list/            ❌ negative plans
        ├── inval-plan
        ├── inval-plan.idx
        ├── inval-plan.1
        └── inval-plan.1.idx
```

- ✅ A **positive plan** must execute and satisfy the goal.
- ❌ A **negative plan** is annotated with the expected first failure index in
  its matching `.idx` file. For a plan with `n` actions, index `n` denotes a
  terminal goal discrepancy.

## 📊 Benchmarks

| Benchmark | Groups | Tasks | Injected errors | Positive plans | Negative plans |
|:--|:--:|:--:|:--|:--:|:--:|
| `benchmarks/action` | 15 | 405 | 76 action | 253 | 135 |
| `benchmarks/grounding` | 24 | 237 | 313 grounding | 237 | 108 |
| `benchmarks/mixed` | 20 | 200 | 40 action + 200 grounding | 200 | 55 |

- **Action-only** is adopted from prior action-repair work.
- **Grounding-only** and **mixed** are built from classical planning domains
  in the Fast Downward collection. Each mixed group has 10 tasks, two shared
  action errors, and one grounding error per task.
- Errors are sampled from atoms along a verified reference plan's execution
  trace, and an error is kept only if removing it changes at least one
  recorded plan outcome, so **every injected error is observable**.
- Trusted models and injection records are used only to build the benchmarks
  and to score exact recovery. **Repair methods only see the flawed models and
  the plan evidence.**

See [`benchmarks/mixed/README.md`](benchmarks/mixed/README.md) for details.

## 🧪 Experiments

| Experiment | Question | Docs |
|:--|:--|:--|
| 🏁 **Main results** | How do the three methods compare across action-only, grounding-only, and mixed flaws? | [`results/main-five-runs/`](results/main-five-runs/) |
| 💰 **Cost sensitivity** | How do relative edit costs affect error attribution and completion? | [`cost_experiment/README.md`](cost_experiment/README.md) |
| 🔢 **Error-count ablation** | How do the methods behave as the numbers of action and grounding errors grow? | [`error_count_experiment/README.md`](error_count_experiment/README.md) |

## 🧭 Current scope and future work

The evaluation uses classical planning domains with injected flaws motivated
by embodied-planning pipelines, and negative plans with precisely annotated
failure points. Directions we see for bringing joint repair closer to
deployed embodied systems include:

- collecting richer cross-task evidence to reduce attribution ambiguity;
- learning reliability-aware repair costs;
- reducing reliance on precisely annotated failure points;
- incorporating uncertainty from perceptual grounding.

## 🗂️ Repository layout

```text
.
├── main.py                        🛠️ ActionRepair entry point
├── grounding-main.py              📍 GroundingRepair entry point
├── joint-main.py                  🔗 JointRepair entry point
├── run_grounding_repair_tasks.py  parallel task-level GroundingRepair runner
│
├── model/                         domains, tasks, plans, and repair objects
├── repairer/                      the three repair algorithms and constraints
├── hitter/                        MaxSAT and hitting-set support
├── utils/                         matching and type utilities
├── fd/                            bundled PDDL parser modules
│
├── benchmarks/
│   ├── action/                    reused action-model repair benchmark
│   ├── grounding/                 grounding-only benchmark
│   └── mixed/                     mixed action/grounding benchmark
├── cost_experiment/               JointRepair cost sensitivity
├── error_count_experiment/        mixed error-count ablation
└── results/main-five-runs/        archived main experiment results
```

**Keywords:** embodied planning · agentic robotics · symbolic world models ·
automated planning · PDDL · model repair · symbol grounding · neuro-symbolic
planning · MaxSAT · plan validation

## 📝 Citation

Citation details will be added once the paper is published.

## 📜 License

This project is released under the **GNU General Public License v3.0**; see
[`LICENSE`](LICENSE).

The `fd/` directory contains PDDL parsing and translation modules adapted from
the [Fast Downward](https://www.fast-downward.org/) planning system, which is
distributed under the GNU GPL v3 (or later).
