# Overview — CR.py architecture

One file, ~6,500 lines, fifteen labeled sections. Data flows downward:
**spec → twin → pipeline → network → audits → reports → GUI**.

```
SiteSpec ──► CoralReefTwin ──► RestorationPipeline ──► honesty audits
                │                                            │
                ├──► ZonedTwin (4 coupled zones)             ▼
                ├──► NetworkTwin / NetworkTwin2D ──► report_* ──► CLI text
                └──► run_gui (REEF tab + report tabs)          or GUI tabs
```

Every dataclass is constructed via `dataclasses.replace(base, ...)` when
deriving a variant — a hard convention, because hand-built field-by-field
constructors silently dropped `omega_trend_per_yr`/`slr_m_per_yr` twice
(zones + calibration; both fixed, selftest-guarded). `SiteSpec.__post_init__`
rejects non-finite or `<= 0` `area_m2` at construction.

## Section map

| Lines | Section | Contents |
|---|---|---|
| ~125 | 1 — CONSTANTS | `ECO` dict — 59 ecological/economic parameters, each with an inline literature note; `PROVENANCE` maps all 59 to `Projectinfornmational.md` sections (selftest-enforced) |
| ~288 | 2 — FORMULA LIBRARY | Textbook formulas only: Beer–Lambert PAR, Q10, Gaussian thermal performance, NOAA degree-heating-weeks, logistic growth, settlement/Allee factors, carbonate budget, 1-D + 2-D advection–diffusion kernels, spawn gate, portfolio growth, Shannon H′, experience curve |
| ~442 | 3 — SPEC & STATE | `SiteSpec` (16 fields, `__post_init__` area guard), `Intervention` (13 priced levers), `ReefState` (38 fields incl. recorded forcings), `Stage` enum, `STAGE_INFO`/`STAGE_ORDER`, `LEVER_COST`/`LEVER_DESC`, `ZONE_PROFILES`, `SPECIES`, `SCENARIOS` |
| ~566 | 4 — PIPELINE | `RestorationPipeline`: 9 gated stages (8 work stages + COMPLETE), nominal durations/costs, live `gate_status()`, continuous stage billing incl. gate-wait, learning factor ×0.92/stage floored at 0.5, fast-track pre-banking |
| ~879 | 5 — THE ENGINE | `CoralReefTwin.step(dt)`: environment forcings, consumer guilds, NEC budget, coral growth + recruitment chain, competition + algal-lock hysteresis, 4 stochastic stressor classes, stress memory, lever effects, accounting + conservation clamp + `_INVARIANTS` audit |
| ~1273 | 6 — SCALE-UP | `NetworkSpec`, analytic branching logistic `network_trajectory` (the pathway to 400%), `goal_audit`, `derived_daughters`, `measured_daughters`, `connectivity_ablation` |
| ~1411 | 6b — COUPLED NETWORK | `NetworkTwin` (1-D plume on a site line) + `NetworkTwin2D` (areal kernel on a grid): kernel-diluted export, self-recruit split, spawn gating, establishment threshold, emergent colonization, leave-one-out site value |
| ~1651 | 6c — CALIBRATION | `parse_calibration` (fully validated CSV ingest), `_linfit`, `fit_site_from_obs` (replace-inherited spec), `state_from_obs`, `_holdout_split`, `calibration_rmse`, growth/graze scalar search, identifiability table |
| ~1936 | 6d — ZONATION | `ZonedTwin`: hectare → 4 coupled zone twins (`ZONE_PROFILES`), panmictic larval exchange, area-weighted `aggregate()` |
| ~2013 | 6e — COST AUDIT | `scale_cost_audit`: experience-curve unit costs `(cum_sites/10)^-0.12` floored at 40%, program sites billed full / colonized 25% protect share, flat-rate counterfactual |
| ~2056 | 7 — HONESTY LAYER | `honesty_audit`: conservation check, NEC trajectory, `goal_audit` projection, REFUSAL/SCENARIO/RULE labels, `evidence_map` trust tiers |
| ~2111 | 8 — FORMATTERS | `_fmt_usd`/`_fmt_kg`/`_fmt_area`/`_fmt_years`, shared printers: `_print_site_spec`, `_print_lever_report`, `_print_stage_recipe`, `_print_field_quantities`, `_print_model_loop`, `_print_equations` (the 12-group math sheet), `_print_seeding_procedure`, `_print_network_config`, `_print_state_dump`, `_stage_label_at` |
| ~2613 | 9 — REPORTS | One `report_*` per CLI flag + `selftest()` (81 checks, per-step invariants ON) |
| ~4446 | 10 — GUI + CLI | `run_gui` dashboard (REEF tab, 9 report tabs, control panel, 5 info pages), `report_guitest`, `_build_parser`, `main` |

## Core objects

**`SiteSpec`** — 16 fields, all with literature defaults:

| Group | Fields |
|---|---|
| identity/scale | `name`, `area_m2` (10,000 m² = 1 ha; must be finite and >0) |
| depth/light | `depth_m` (6.0), `turbidity_ntu` (2.0), `exposure` (0.5) |
| climate | `sst_mean_c` (28.0), `sst_trend_c_yr` (0.02), `omega` (3.8), `omega_trend_per_yr` (−0.001), `slr_m_per_yr` (0.003) |
| ecology | `herbivore_g_m2` (45), `cca_cover` (0.10), `connectivity_km` (20), `nursery_km` (20) |
| water quality | `din_umol` (0.5), `sediment_mg_l` (5.0) |

**`Intervention`** — 13 effort levers, each clamped to [0,1] inside
`_effective()`; cost = `LEVER_COST[k] × effort × area_m2` per year:

| Lever | $/m²/yr @1.0 | What it is → modeled effect |
|---|---|---|
| `microfrag` | 3.00 | microfragmentation (25–50× field growth) → +300% cover-growth rate once density ≥ Allee threshold |
| `grazer_boost` | 1.00 | supplemental herbivory → +200 g/m² equivalent grazing, ×3 K_fish ceiling |
| `cca_inoculate` | 0.50 | CCA crust inoculation → faster CCA recovery, +20% CCA cap |
| `ivf_seed` | 2.00 | Coral-IVF larval seeding → settlement ×50 (ivf_settle_mult) |
| `nutrient` | 0.50 | nutrient subsidy (fish aggregation) → +50% calcification |
| `density` | 2.00 | above-Allee outplant density → +5 colonies/m² equivalent on the Allee factor |
| `heat_rescue` | 4.00 | shading/cooling during DHW → −60% bleach mortality |
| `genet_select` | 0.50 | heat-adapted stock selection → +0.5 °C t_opt & MMM, portfolio reweight |
| `fast_track` | 0.50 | parallel pipeline → SUBSTRATE + BALANCE progress banked during NURSERY |
| `adaptive` | 1.50 | closed-loop adaptive management → 9 trigger rules adjust other levers |
| `urchin` | 1.50 | urchin translocation → +150 g/m² equiv grazing + raised urchin K |
| `probiotic` | 2.00 | microbiome dosing → −60% disease mortality |
| `mpa` | 0.75 | no-take protection → +50% fish K, +50% predator K |

**`ReefState`** — 38 fields, the live state vector: benthic covers
(coral/algae/CCA), colonies + genets + branch_frac, carbonate budget
(`cum_nec_kg_m2`, `carbonate_kg_m2`, `last_nec`, `nec_streak_yr`),
consumers (fish/urchin/pred), larvae (in/pool), stress memory
(`therm_tol`, `bleach_growth_supp`, `din_pulse`, `algal_lock_yr`),
event counters + last-event years (bleach/storm/disease/COTS),
`mature`, `spent_usd`, `biodiv`, `gpp_g_m2_d`, `struct_complexity` —
and the **recorded forcings** (`sst_c`, `omega_arag`, `din_umol_eff`,
`depth_eff_m`, `par_frac`). Forcings are recorded per step because
`twin.sst()` consumes RNG draws — displays MUST read state, never
recompute (selftest-enforced convention).

**`RestorationPipeline`** — holds each stage until its real-world gate
passes; bills continuously (gate-wait burns budget); records
span vs nominal + per-stage cost in `stage_history`; `fast_track` banks
SUBSTRATE+BALANCE progress during NURSERY; reports INCOMPLETE honestly
on bounded horizons; `mature` flips only when the SEEDING gate
(≥40% cover) is verified at stage completion.

**`CoralReefTwin`** — deterministic-per-seed simulator
(`random.Random(seed)`); every `step()` draws events, so dt is part of
the realization — the GUI steps dt=0.25 to replay `--plan` exactly
(verified: identical end state). `sst()` memoizes per-step so
calcification, DHW and adaptive rules see the SAME annual SST; all
render/equation paths read the memo or recorded forcings only.

## The model loop (exact order inside every `step(dt)`)

`CoralReefTwin.step()` runs this fixed sequence — also printed live in
`--plan` as "MODEL LOOP":

1. **ENVIRONMENT** — `year += dt`; SST = mean + trend×t + ENSO draw;
   `omega_eff` = omega + trend×t; `depth_eff` = depth + (SLR − keep-up
   accretion)×t; DIN pulse decay (−0.5/yr); Beer–Lambert PAR;
   calcification multiplier `cal` (thermal × Q10 × PAR × omega gate
   × nutrient × exposure).
2. **CONSUMERS** — K_fish (food + structure + protection ceiling), fish
   logistic; K_urchin (structure × water quality × translocation),
   urchin logistic; `graze_eff` assembled; fish-excretion feedback
   into `cal`; predator logistic on 0.2×graze_eff.
3. **CARBONATE** — G = cover×8.0×cal; E = (1.5+2.0×algae)×(1−relief);
   NEC = G−E → cum NEC, streak, retained framework (+15% sand export),
   structural complexity ±0.02/yr.
4. **CORAL** — logistic cover growth toward `K_cover = min(0.85,
   0.30+0.60·cal)`, r decomposed (r×scale×cal×outboost×g_mix×supp×
   portfolio); then the recruitment chain: supply → settlers
   (CCA ×5 / IVF ×50) → sediment/complexity/omega/mortality/Allee
   filters → recruits; branch_frac drift; `larvae_pool` if mature.
5. **COMPETITION** — algae logistic-ish with DIN subsidy + graze term +
   free-space limit; algal-lock hysteresis accumulate/recover;
   coral↔algae displacement with lock-amplified rate; CCA recovery
   only where `graze_eff ≥ herbivore_min`.
6. **STRESSORS** — DHW bleaching (frac mortality, therm_tol +0.3,
   massive-shift selection, 2-yr suppression), storm (12%/yr,
   depth-attenuated hit, DIN pulse +1.0), disease (10%/yr ×post-bleach
   boost, urchin co-mortality 50%), COTS (6%/yr base, predator-
   suppressed, DIN-amplified, needs cover>30%, −25% hit).
7. **PIPELINE** — `pipe.step()`: stage timer, gate check, billing
   `cost_m2×learning×area/dur`, stage work effects (genets/CCA/
   complexity/colonies/cover floor); lever spend → `spent_usd`.
8. **ACCOUNTING** — Shannon H′ (portfolio shares + genet richness),
   GPP proxy, benthic conservation clamp (proportional rescale ≤1.0),
   `_INVARIANTS` audit (finite + conserved, raises on violation),
   history row appended.

## The seeding chain (cross-cutting mechanics)

The end-to-end larval pathway every report references:

```
mature site (SEEDING gate passed: cover>=40%, verified at completion)
  -> local_larvae = 0.1*cover  [/m2/yr, halved under bleach_growth_supp]
  -> x spawn_factor(sst): 0.4 -> 1.0 as SST -> MMM  (warm-season pulse)
  -> x site.area_m2 -> larvae/yr/site
  -> x pelagic_survival 0.005 -> x establishment 0.10
  -> self-recruit 0.35 returns home; rest enters kernels
  -> 1-D plume (or 2-D areal kernel) -> arrivals accumulate per cell
  -> cell colonizes at arrivals >= 0.005/m2 -> daughter twin founds
     at cover 0.03 -> runs its own pipeline -> matures ~8 yr
     -> daughters/gen  (analytic ~3.0 UPPER BOUND vs measured ~0.17
        -- the honesty gap, attributed in --feasibility)

  ASSISTED PATHWAY (--assisted, the gap closure):
  -> program intercepts assisted_frac of export BEFORE pelagic mortality
  -> rear+transport survival 0.30 (vs pelagic 0.005 -- a 60x bypass)
  -> delivery to a working set of target cells, nearest first
     (program capacity is finite; uniform spreading dilutes below
     threshold -- verified: dilution defeats low effort at 32 cells)
  -> establishment on prepared substrate 0.10 (same as natural)
  -> ops cost $75k/source-yr at full effort (SCENARIO)
  -> measured: up to 2.95 d/g at effort 1.0/32 cells -- multiplication
     threshold crossed, goal yr 93, marginal cost 0.58x pipeline

arrival on ANY site -> larvae_in_m2 (consumed next step)
  -> settlement_rate = supply x (1+4*CCA_eff) x (1+49*IVF)
  -> x sed_ok (exp penalty >10 mg/L) x (0.6+0.4*complexity)
  -> x (0.6+0.4*omega_ok) x (1-recruit_mortality=0.1)
  -> x allee_factor (d/5)^2
  -> recruits -> coral_cover (capped at K_cover)
```

## Per-tab detail coverage

| Tab | Report | Operational detail shown |
|---|---|---|
| PLAN | `report_plan` | spec dump, lever glossary (is/does/$·yr ×13), nominal stage plan, **operational recipe** (method/uses/mechanics ×9), **field quantities** (spec×gate manifest: 50k fragments, 4,167 frags/genet, 1,500 m² CCA, 300 kg grazers, 400 larvae/yr), **model loop** (the 8-part step order), live gate transitions, **stage audit** (span vs nominal, per-stage billing, gate waits), **THE MATH** (12-group equation sheet, live numbers), annual trajectory w/ stage-per-row, **8-step seeding procedure w/ live numbers**, full state dump, honesty audit, 5-seed spread, pipeline log |
| SIMULATE | `report_simulate` | spec, trajectory w/ stage-per-row + DHW, **pipeline stage audit**, **THE MATH**, lever glossary, state dump |
| VALIDATE | `report_validate` | methodology preamble, **observable→state-field source map**, 17 literature envelopes incl. 3 constructed case studies (Reef-Star pace, Apo MPA cascade, degraded-trap), honest gaps list |
| ZONES | `report_zones` | zone profiles, per-zone table (cover/fish/NEC/larv export/recv/stage), **THE MATH on a zone twin** (spec overrides applied), zone mechanics + honest note |
| NETWORK | `report_network` | dispersal config dump, **kernel equation + daughters arithmetic**, **exact dispersal chain**, per-site lines (cover/fish/NEC/export/stage/mature), network aggregate, founding events, leave-one-out site value, measured d/g |
| NET-2D | `report_network2d` | same machinery on the areal kernel + grid map of colonized cells |
| FEASIBILITY | `report_feasibility` | NetworkSpec dump, analytic pathway + sensitivity grid, derived daughters (expanded arithmetic), saturated 6-cell vs uncapped 40-cell probes (the honest two-bound design), 7-row bottleneck attribution, assisted-connectivity probe illustration, **cost-curve mechanics** + spend table |
| MAXIMIZE | `report_maximize` | **lever glossary**, objective index definition, **full search trace** (every kept move w/ index deltas, per-pass reject counts, efficiency refinements), optimal setting, contrast site |
| EVIDENCE | `report_evidence` | 16 graded outputs: trust tier (FIT/LITERATURE/DERIVED/ASSUMED/SCENARIO) + dominant uncertainty + upgrade path each |
| `--assisted` | `report_assisted` | **the gap-closure report**: mechanism dump, ensemble dose-response grid (effort × working-set, 3 seeds, mean±sd d/g, colonizations, marginal $/colonization), multiplication-threshold crossings, audited goal trajectory on best measured rate, cost comparison vs pipeline, SCENARIO-parameter honesty close |
| `--guarantee` | `report_guarantee` | abandonment discipline mechanics, ensemble outcome table (success/abandoned/in-progress + costs), Wilson bound, floor km2 per budget, climate stress test, breaking-point honesty |
| `--fetch` | `report_fetch` | NOAA CRW ERDDAP download (coverage-clamped, 404-retry), annual aggregation, calibration CSV write, thermal-fit preview, merge instructions |

## The GUI in one paragraph

`run_gui` renders a fixed 1600×900 design canvas letterboxed into the
resizable window (resize clamped — a degenerate 0-size event cannot
crash the coordinate mapping). A background worker computes the 9 report
tabs (fastest-first, per-tab status dots). The REEF tab is a pure
function of `ReefState` + recorded forcings — water = the twin's own
Beer–Lambert field tinted by sediment/DIN/turbidity + SST anomaly,
mosaic = exact cover fractions at stable patch positions with per-type
physical relief, colonies = density/morphology/genetics/bleach/omega/
disease state anchored on substrate, biota = population fields,
debris/lesions/starfish inside their documented post-event windows,
8-gauge rail = recorded forcings. Animation phase is `s.year + acc`
(simulated time): the scene is a deterministic function of state and
freezes on pause. The stage bar shows live gate condition + time-in-
stage; the HUD carries the process log (stage completions w/ cost +
gate waits, disturbance events, newest first) plus derived `cal`/`graze`
diagnostics. `--guitest` drives the real loop headlessly under the SDL
dummy driver with patched input injection (all 10 tabs by key + click,
overlays, scroll, resize, slider drags, pause/resume, scenario cycle,
reroll, reset, screenshots → `guitest_shots/`).

## Key invariants (selftest-enforced, 81 checks)

- Benthic covers conserve ≤ 100% every step (`_INVARIANTS` audits
  conservation + finiteness per step).
- Carbonate accounting: standing framework vs cumulative NEC vs budget.
- Stage billing continuous (gate-wait accrues); gates never skip;
  INCOMPLETE never fabricates completion; stage labels honest mid-run.
- `Intervention` fields ↔ `LEVER_COST` ↔ `LEVER_DESC` symmetric coverage
  (a missing key is a billing `KeyError` — now caught at test time).
- Every `Stage` has `STAGE_INFO` + `STAGE_RECIPE`.
- Every ECO constant has a provenance entry (selftest-enforced).
- Zone + calibrated specs inherit every non-overridden field
  (the `replace()` drift regressions).
- `vars(Intervention())` order drives the maximize search (no
  hardcoded lever list to misalign).
- RNG discipline: `self.rng` confined to `step()` + network founding;
  `sst()`/`weekly_sst()` never called from display/equation paths
  (recorded forcings + memo only) — render cannot perturb a realization.
- Parser builds on any Python (3.14 eager `%`-help validation regression).
- dt is NOT convergence-tested (stochastic events dominate) — ensemble
  means reported, selftest only smoke-checks dt agreement.
