# CoralReefs — CR.py

A single-file, standalone **coral reef digital twin + restoration pipeline +
tabbed GUI dashboard**. Everything — physics, ecology, economics, networks,
calibration, reports, selftest, GUI, and the GUI drive test — lives in one
file: `CR.py` (~5,250 lines).

## Requirements

- Python 3.12+ (verified on 3.12 and 3.14.7 — the latter's eager argparse
  `%`-help validation is covered by a selftest regression)
- `pygame` — optional, for the GUI dashboard. Missing it falls back to the
  `--plan` text report. Install: `pip install -r requirements.txt`
- Everything else is Python stdlib — no numpy, no scipy.

## Quickstart

```
python CR.py                # tabbed GUI dashboard (bare launch)
python CR.py --plan         # the step-by-step pipeline as text
python CR.py --selftest     # 65 checks + conservation audits (must pass)
python CR.py --guitest      # headless scripted-input test of the dashboard
```

## The GUI dashboard

Bare launch (or `--viewer`) opens a resizable, letterboxed window:

- **REEF tab** — live animated reef, every element bound to real model state:
  Beer–Lambert PAR water column tinted by sediment/DIN/turbidity and SST
  anomaly; cover mosaic at exact fractions with per-type relief; colonies
  sized/shaped by `colonies_m2`/`branch_frac`/`genets`, whitened by bleaching,
  dimmed by omega limitation; fish/urchins/predators/planulae/sediment drawn
  from the real population fields; storm debris / disease lesions / COTS
  starfish during their documented post-event windows; 8-gauge instrument
  rail (SST, omega, PAR, depth, DIN, turbidity, sediment, DHW) reading the
  forcings recorded in `ReefState`. Animation phase runs on simulated time —
  deterministic per state, freezes when paused.
- **9 report tabs** — PLAN, EVIDENCE, SIMULATE, VALIDATE, ZONES, NETWORK,
  NET-2D, FEASIBILITY, MAXIMIZE, computed in a background thread
  (fastest-first, per-tab status dots).
- **Control panel** — pause/reset/reroll, sim-speed slider, climate-scenario
  cycle, 13 live intervention-lever sliders wired to `twin.iv`, info pages,
  help overlay, screenshot key (S → `CR_dashboard.png`).

**Controls:** click tabs or 1–0 / TAB / arrows to switch; wheel / PgUp /
PgDn / Home / End scroll; SPACE pause; P toggle panel; I info; H help;
S screenshot; ESC quit.

## Command reference

| Command | What it does |
|---|---|
| `--plan` | Live pipeline: full site spec, 13-lever table, stage plan, live gate status per transition, stage audit, annual trajectory, full state dump |
| `--simulate YEARS` | Twin trajectory + site spec + levers + state dump |
| `--feasibility` | Audited pathway to the 400% goal; NetworkSpec dump, measured-vs-derived connectivity bounds, bottleneck attribution |
| `--report` | Pipeline + feasibility + honesty audit |
| `--viewer` | GUI dashboard (same as bare launch) |
| `--guitest` | Headless scripted-input drive test of the GUI → `guitest_shots/` |
| `--selftest` | 65 unit checks + per-step conservation invariants |
| `--validate` | 17-observable literature-envelope benchmark |
| `--network` | 1-D coupled multi-site dispersal network + config dump |
| `--network2d` | 2-D areal advection-diffusion network |
| `--zones` | Within-site zonation (4 coupled zone twins) |
| `--maximize` | Searches the 13 intervention levers |
| `--survey` | Candidate-site scoring & selection |
| `--budget` | Budget-constrained feasibility under both connectivity regimes |
| `--sensitivity` | One-at-a-time parameter sweep |
| `--lhs N` | Joint Latin-hypercube sensitivity |
| `--ensemble N` | N-seed statistics (ranges, never single draws) |
| `--deep N` | Deep-UQ goal audit under analytic AND measured connectivity |
| `--calibrate FILE.csv` | Fit twin to real site observations (in-sample + holdout RMSE, identifiability table) |
| `--calibrate-template F` | Write a calibration CSV skeleton |
| `--provenance` | ECO constant → knowledge-base section map (59/59) |
| `--evidence` | Trust-tier map of every headline output |
| `--scenario NAME` | `current` / `high_emissions` / `mitigation` climate futures |
| `--seed N` | Reproducible stochastic runs |
| `--years N`, `--start-sites`, `--seed-per-site` | Horizon / network knobs |

## Repository layout

```
CR.py                      the entire system (monolith)
AGENTS.md                  working notes & conventions for maintainers
ProjectGoal.md             mission + verified results + remaining work
Projectinfornmational.md   literature knowledge base feeding ECO constants
ReferenceCode/             companion reference engines (input material)
requirements.txt           optional pygame
```

## Verification

```
python CR.py --selftest    # 65/65 PASS
python CR.py --validate    # 17/17 envelope checks
python CR.py --guitest     # rc=0, ~1400 frames, 13 screenshots
```
