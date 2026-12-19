# Overview — CR.py architecture

One file, ~5,250 lines, ten sections. Data flows downward:
**spec → twin → pipeline → network → audits → reports → GUI**.

```
SiteSpec ──► CoralReefTwin ──► RestorationPipeline ──► honesty audits
                │                                            │
                ├──► ZonedTwin (4 coupled zones)             ▼
                ├──► NetworkTwin / NetworkTwin2D ──► report_* ──► CLI text
                └──► run_gui (REEF tab + report tabs)          or GUI tabs
```

## Section map

| Lines | Section | Contents |
|---|---|---|
| ~125 | 1 — CONSTANTS | `ECO` dict: every ecological parameter with inline literature note; `PROVENANCE` maps all 59 constants to knowledge-base sections |
| ~288 | 2 — FORMULA LIBRARY | Real textbook formulas only: Beer–Lambert, Q10, thermal performance curve, DHW accumulation, aragonite factor, advection-diffusion kernel, logistic branching, experience curves |
| ~442 | 3 — SPEC & STATE | `SiteSpec` (16 site fields), `Intervention` (13 priced levers), `ReefState` (~40 fields — every tracked variable incl. recorded forcings), `Stage` enum |
| ~558 | 4 — PIPELINE | `RestorationPipeline`: 9 gated stages, nominal durations/costs, live `gate_status()`, stage billing, bounded advancement |
| ~742 | 5 — THE ENGINE | `CoralReefTwin.step(dt)`: benthic cover dynamics, colonies/genets, carbonate budget (NEC), fish/predator/urchin guilds, larval pool, stochastic events (bleach/storm/disease/COTS), stress memory, lever effects, per-step conservation invariants |
| ~1136 | 6 — NETWORK | `NetworkSpec`, analytic branching pathway to 400% |
| ~1270 | 6b — COUPLED NETWORK | `NetworkTwin` (1-D plume) + `NetworkTwin2D` (areal advection-diffusion kernel); emergent colonization, measured daughters/gen, bottleneck ablation |
| ~1510 | 6c — CALIBRATION | CSV ingest, least-squares SST fit, growth/graze scalar fit, in-sample + holdout RMSE, identifiability table |
| ~1802 | 6d — ZONATION | `ZonedTwin`: hectare → 4 coupled zone twins with panmictic larval exchange |
| ~1881 | 6e — COST AUDIT | Experience-curve (learning-rate) program spend vs flat-rate counterfactual |
| ~1923 | 7 — HONESTY LAYER | Conservation audits, goal refusals, SCENARIO labeling, trust tiers |
| ~1978 | 8 — FORMATTERS | `_fmt_usd`, shared `_print_site_spec`/`_print_lever_report`/`_print_network_config`/`_dump_state` helpers |
| ~2114 | 9 — REPORTS | One `report_*` per CLI flag + `selftest()` (65 checks) |
| ~3803 | 10 — GUI + CLI | `run_gui` dashboard (REEF tab, report tabs, control panel, overlays), `report_guitest`, `_build_parser`, `main` |

## Core objects

- **`ReefState`** — the live state vector (~40 fields): covers, colonies,
  genets, carbonate budget, consumers, larvae, stress memory, event
  counters + last-event years, spend, and the **recorded forcings**
  (`sst_c`, `omega_arag`, `din_umol_eff`, `depth_eff_m`, `par_frac`).
  Forcings are recorded per step because `twin.sst()` consumes RNG draws —
  displays read state, never recompute.
- **`CoralReefTwin`** — deterministic-per-seed simulator
  (`random.Random(seed)`); every `step()` draws events, so dt is part of
  the realization — the GUI steps dt=0.25 to replay `--plan` exactly.
- **`RestorationPipeline`** — holds each stage until its real-world gate
  passes; bills continuously; reports span vs nominal and gate-wait
  overruns; honestly reports INCOMPLETE on the bounded horizon.
- **`Intervention`** — 13 effort levers [0,1] with annualized per-site
  cost; GUI sliders write `twin.iv` live.

## The GUI in one paragraph

`run_gui` renders a fixed 1400×900 design canvas letterboxed into the
resizable window. A background worker computes the 9 report tabs
(fastest-first). The REEF tab is a pure function of `ReefState` + recorded
forcings — water = the twin's own Beer–Lambert field, mosaic = exact
cover fractions at stable patch positions, colonies = density/morphology/
genetics/bleach/omega/disease state, biota = population fields, debris/
lesions/starfish inside their post-event windows, gauges = recorded
forcings. Animation phase is `s.year + acc` (simulated time), so the
scene is deterministic and freezes on pause. `--guitest` drives the real
loop headlessly under the SDL dummy driver with patched input injection.

## Key invariants (selftest-enforced)

- Benthic covers conserve ≤ 100% every step (`_INVARIANTS`).
- Carbonate accounting: standing framework vs cumulative NEC vs budget.
- Stage billing continuous; gates never skip; INCOMPLETE never fabricates.
- Every ECO constant has a provenance entry (59/59).
- Parser builds on any Python (3.14 eager `%`-help validation regression).
- Display dumps render every subsystem; stage labels honest mid-pipeline.
