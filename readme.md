# CoralReefs — CR.py

A single-file, standalone **coral reef digital twin + restoration pipeline +
tabbed GUI dashboard**. Everything — physics, ecology, economics, networks,
calibration, reports, selftest, GUI, and the GUI drive test — lives in one
file: `CR.py` (~6,500 lines).

## Requirements

- Python 3.12+ (verified on 3.12 and 3.14.7 — the latter's eager argparse
  `%`-help validation is covered by a selftest regression)
- `pygame` — optional, for the GUI dashboard. Missing it falls back to the
  `--plan` text report. Install: `pip install -r requirements.txt`
- Everything else is Python stdlib (17 modules) — no numpy, no scipy.

## Quickstart

```
python CR.py                # tabbed GUI dashboard (bare launch)
python CR.py --plan         # the step-by-step pipeline as text
python CR.py --selftest     # 81 checks + conservation audits (must pass)
python CR.py --guitest      # headless scripted-input test of the dashboard
```

## The GUI dashboard

Bare launch (or `--viewer`) opens a resizable, letterboxed window
(1600×900 design canvas):

- **REEF tab** — live animated reef, every element bound to real model
  state: Beer–Lambert PAR water column tinted by sediment/DIN/turbidity
  and SST anomaly; cover mosaic at exact fractions with per-type
  physical relief; colonies sized/shaped by `colonies_m2`/`branch_frac`/
  `genets`, whitened by bleaching, dimmed by omega limitation; fish/
  urchins/predators/planulae/sediment drawn from the real population
  fields; storm debris / disease lesions / COTS starfish during their
  documented post-event windows; 8-gauge instrument rail (SST, omega,
  PAR, depth, DIN, turbidity, sediment, DHW) reading the forcings
  recorded in `ReefState`. Animation phase runs on simulated time —
  deterministic per state, freezes when paused. The pipeline stage bar
  shows the live **gate status** (`GROWTH: 0.2/2.0 yr in stage | gate:
  NEC-positive streak 0.0/2.0 yr`) and the HUD carries a **process
  log** — the latest stage completions (with costs + gate waits) and
  disturbance events, newest first — plus derived `cal` (calcification
  multiplier) and `graze` (effective herbivory) diagnostics alongside
  the raw state.
- **9 report tabs** — PLAN, EVIDENCE, SIMULATE, VALIDATE, ZONES,
  NETWORK, NET-2D, FEASIBILITY, MAXIMIZE — each rendering its full
  `report_*` output, computed in a background thread (fastest-first,
  per-tab status dots).
- **Control panel** — pause/reset/reroll, sim-speed slider,
  climate-scenario cycle, 13 live intervention-lever sliders wired to
  `twin.iv`, 5 info pages (WHAT THIS IS / THE HONESTY LAYER / THE
  PIPELINE / THE MATH / CONTROLS), help overlay, screenshot key
  (S → `CR_dashboard.png`).

**Controls:** click tabs or 1–0 / TAB / arrows to switch; wheel /
PgUp / PgDn / Home / End scroll; SPACE pause; P toggle panel; I info;
H help; S screenshot; ESC quit.

## Command reference

| Command | What it does |
|---|---|
| `--plan` | The complete step-by-step process: site spec, **lever glossary** (what each of the 13 levers physically is + its modeled mechanism + $/yr), nominal stage plan, **operational recipe** (method \| materials \| exact state mechanics ×9), **field quantities** (spec×gate manifest: 50k fragments, 4,167 frags/genet, 1,500 m² CCA, 300 kg grazers, 400 larvae/yr), **model loop** (the exact 8-part step order), **THE MATH** (12-group equation sheet — every governing formula with this run's live numbers substituted), live gate transitions, **stage audit** (span vs nominal, per-stage billing, gate waits), annual trajectory w/ stage-per-row, **8-step seeding procedure** w/ live numbers, full state dump, honesty audit, 5-seed spread, pipeline log |
| `--simulate YEARS` | Twin trajectory w/ stage-per-row + DHW + site spec + **pipeline stage audit** (span vs nominal, per-stage cost, gate waits, completion status) + **THE MATH** + lever glossary + state dump |
| `--feasibility` | Audited pathway to the 400% goal: NetworkSpec dump, analytic branching + sensitivity grid, derived daughters (expanded arithmetic), **two-probe design** — saturated 6-cell (habitat-limited lower bound) vs uncapped 40-cell (dispersal-limited measured), 7-row bottleneck attribution w/ field remedies, **cost-curve mechanics** (experience exponent `(cum_sites/10)^-0.12` floored at 40%, colonized billed 25% protect share) + spend table |
| `--assisted` | **The gap-closure report**: assisted-connectivity ensemble dose-response (effort × working-set grid, 3 seeds, 80-cell deep habitat) — measured d/g ± spread per configuration, marginal cost per colonized site vs the direct pipeline, configurations crossing the multiplication threshold d/g = 1.0, audited goal trajectory on the best measured rate. Verified: natural 0.17 → assisted 2.95 d/g, 16.0× baseline in 200 yr (goal yr 93), marginal cost 0.58× pipeline |
| `--fetch LAT LON` | **M1 data feed, live**: downloads real NOAA Coral Reef Watch monthly 5km SST (CoastWatch ERDDAP, 1985-present) for the nearest gridpoint, aggregates annual means, writes a calibration CSV; coverage-clamped + retry-robust. Verified end-to-end: Lizard Island GBR 1996-2026 → fitted mean 26.33 °C, +0.025 °C/yr |
| `--guarantee` | **The progress floor**: go/no-go abandonment bounds every loss (stalled gate > 3x nominal duration → write-off; verified $56k vs $1M unbounded); ensemble per-site outcomes + Wilson-conservative success probability + cost-per-success incl. sunk failures → guaranteed km2 per budget level **even if connectivity contributes zero**; climate stress test + honest breaking points |
| `--report` | `--plan` + `--feasibility` + a fresh 15-yr run's honesty audit |
| `--viewer` | GUI dashboard (same as bare launch) |
| `--guitest` | Headless scripted-input drive test of the real GUI (SDL dummy driver, patched input): all 10 tabs by key + click, overlays, scroll, resize, slider drags, pause/resume, scenario, reroll, reset → ~1380 frames, 15 screenshots in `guitest_shots/` |
| `--selftest` | 81 unit checks + per-step conservation invariants |
| `--validate` | 17-observable literature-envelope benchmark + methodology preamble + observable→state-field source map + honest gaps list |
| `--network` | 1-D coupled 4-site dispersal network: config dump + **kernel equation + daughters arithmetic** + **exact dispersal chain** + per-site lines (cover/fish/NEC/export/stage/mature) + aggregate + founding events + **leave-one-out site value** (colonizations lost per site removed) + measured d/g |
| `--network2d` | 2-D areal advection-diffusion network on a site grid + same machinery + grid map |
| `--zones` | Within-site zonation: hectare → 4 coupled zone twins (FORE-REEF/REEF-FLAT/CREST/BACK-REEF) + per-zone table (cover/fish/NEC/larv export+recv/stage) + **THE MATH on a zone twin** + panmictic-exchange mechanics |
| `--maximize` | Greedy coordinate ascent over the 13 levers: glossary first, **full search trace** (every kept move w/ index deltas, per-pass reject counts, efficiency refinements at 0.25/0.5/0.75), optimal setting, contrast site |
| `--survey` | Candidate-site scoring & selection — the full formula (`0.30·thermal+0.25·grazers+0.20·water+0.10·conn+0.10·expos+0.05·nurs`) + per-candidate sub-score breakdown on the climate-adjusted spec + 2-seed realized outcomes + ranked table (combined 0.5·score+0.5·cover) |
| `--budget` | Budget-constrained feasibility: 9 budget levels × when the money runs out + area reached, under analytic AND measured connectivity (the funding-vs-biology binding order) |
| `--sensitivity` | One-at-a-time parameter sweep (10 site fields, ±literature bounds) ranked by outcome delta |
| `--lhs N` | Joint Latin-hypercube sensitivity: N draws over the same ± bounds, Spearman rank-correlation drivers |
| `--ensemble N` | N-seed ensemble statistics (mean ± sd + range — never single draws) |
| `--deep N` | Deep-UQ goal audit: N LHS draws × perturbed specs → derived AND measured daughters per draw → t_goal/multiplier percentiles under both connectivity regimes |
| `--calibrate FILE.csv` | Fit twin to real observations: validated CSV ingest (year + ≥1 data col — covers or sst_c), least-squares SST fit **evaluated at the first obs row** (absolute calendar years safe), `state_from_obs` initial benthos, growth/graze scalar search, **70/30 holdout design** (in-sample RMSE can't detect overfit), identifiability table; thermal-only files (the `--fetch` output shape) fit thermal params and decline cover scoring rather than verdict vacuously |
| `--calibrate-template F` | Write the calibration CSV skeleton |
| `--provenance` | ECO constant → `Projectinfornmational.md` section map (all keys, selftest-enforced) |
| `--evidence` | Trust-tier map of 16 headline outputs (FIT/LITERATURE/DERIVED/ASSUMED/SCENARIO + dominant uncertainty + upgrade path each) |
| `--scenario NAME` | `current` / `high_emissions` / `mitigation` climate futures (SST/Ω/SLR trend swap) |
| `--seed N` | Reproducible stochastic runs |
| `--years N`, `--start-sites N`, `--seed-per-site N` | Horizon / network-spec knobs |

## Input validation

Every flag validates cleanly — bad input gets a message, not a
traceback: `--years ≥ 0`, `--simulate ≥ 1`, `--ensemble ≥ 1`,
`--lhs ≥ 2` and `--deep ≥ 2` (rank correlation is degenerate below),
`--start-sites`/`--seed-per-site ≥ 0`, `--scenario` restricted to the
three choices, calibration CSV schema-checked (strictly increasing
year, covers in [0,1], finite numerics), `SiteSpec.__post_init__`
rejects non-finite/≤0 `area_m2`. Nonexistent calibration files and
unwritable template paths report `[ERROR]` and return nonzero. `--fetch` validates lat/lon ranges, clamps end-dates to dataset coverage, retries a year back on ERDDAP 404s, and reports fetch/network failures cleanly.

## Repository layout

```
CR.py                      the entire system (monolith, ~6,500 lines)
lizard_sst.csv             worked example: real NOAA CRW SST for Lizard Island,
                           GBR (1996-2026) as fetched by --fetch -- feed straight
                           to --calibrate, or append cover columns for full M1
AGENTS.md                  working notes & conventions for maintainers
ProjectGoal.md             mission + verified results + remaining work
Projectinfornmational.md   literature knowledge base feeding ECO constants
about.md                   what it is + the honest biology + parameters
overview.md                architecture: sections, objects, model loop
readme.md                  this file: requirements, usage, commands
ReferenceCode/             companion reference engines (input material)
requirements.txt           optional pygame
guitest_shots/             --guitest screenshot output
```

## Verification

```
python CR.py --selftest    # 68/68 PASS
python CR.py --validate    # 17/17 envelope checks
python CR.py --guitest     # rc=0, ~1380 frames, 15 screenshots
```
