# About — CR.py Coral Reef Digital Twin

## What it is

CR.py is a **digital twin of a coral reef restoration program**: a
site-level ecological simulator, a gated 9-stage restoration pipeline, a
larval-dispersal network, a cost engine, an audit layer, and a tabbed GUI
dashboard — all in one standalone ~6,000-line file.

It implements the mission in `ProjectGoal.md`: cultivate and seed coral
reefs for maximum growth and sustained ecosystem balance, with the
ambitious target of multiplying living reef area by 400% (5× the
250,000 km² global baseline → 1,250,000 km²) at the fastest rate
*honestly* possible.

## The honest biology

The model is built on real mechanisms, not correlations:

- **Corals are animals farming algae.** Net growth = holobiont energy
  surplus → CaCO₃ accretion, bounded by light (Beer–Lambert PAR:
  `1500·exp(−k·z)` µE against a 400 µE saturation), temperature
  (Gaussian thermal curve at t_opt=27.5 °C, σ=3 °C, with Q10=2.5 below
  optimum), and aragonite saturation (Ω_crit=3.3 gate).
- **A reef grows only if NEC > 0** — gross production
  (cover×8 kg/m²/yr×cal) minus bioerosion (1.5+2.0·algae, damped by
  grazers). Herbivores are the difference: they suppress the macroalgae
  that otherwise outcompete recruits. Ecosystem balance is an explicit
  state variable, not a narrative.
- **Outplanting alone cannot tile a million km²** — labor and cost are
  honestly bounded (outplant is the priciest stage at $15/m²). The only
  multiplicative path is *connectivity*: restored sites mature into
  larval sources that seed new sites — a branching process capped by
  available substrate.
- **Disturbance is first-order** — four stochastic event classes,
  each with a literature probability and a mechanistic hit:

| Stressor | Probability | Hit | Memory left behind |
|---|---|---|---|
| Bleaching (DHW ≥4 °C-wk; mortality ≥8) | whenever DHW crosses | 5%×DHW/4 up to 30% cover ×(1−0.6·heat_rescue) ×(1−0.3·genets/12) ×branch-selectivity | therm_tol +0.3 °C, 2-yr growth suppression, massive-shift selection |
| Storm | 0.12/yr | 20% cover ×exp(−depth/12) ×(0.5+exposure); 30% structure loss | DIN pulse +1.0 µM decaying 0.5/yr (~2 yr) |
| Disease | 0.10/yr ×(1+1.5·exp(−since_bleach/4y)) | 15% cover ×(1−0.6·probiotic); urchin guild co-mortality 50% | post-bleach clustering window |
| COTS | 0.06/yr ×(1+0.5·max(0,DIN−0.5)) ×(1−0.8·pred/10) | −25% cover, −20% colonies (needs cover>30%) | — |

- **Memory is real** — algal dominance accumulates phase-shift lock
  (>50% algae → lock builds 1.0/yr to a 10-yr cap, recovers at 0.5/yr),
  survivors shuffle symbionts toward thermal tolerance, storm runoff
  fertilizes algae for ~2 yr, bleaching suppresses growth and halved
  larval export for ~2 yr.

## Climate futures (`--scenario`)

The site carries a climate trajectory; scenarios swap it wholesale:

| Scenario | SST trend | Ω_arag trend | Sea-level rise |
|---|---|---|---|
| `current` | +0.020 °C/yr | −0.0010/yr | 3.0 mm/yr |
| `high_emissions` | +0.045 °C/yr | −0.0030/yr | 8.0 mm/yr |
| `mitigation` | +0.012 °C/yr | −0.0005/yr | 2.0 mm/yr |

SLR deepens the site — but positive NEC accretes framework that
partially keeps up (keep-up = min(0.005, 0.0004·NEC) m/yr), the
documented "keep-up vs give-up" dynamic: healthy reefs stay shallow,
degraded ones drown faster. Ω declines on its trend — the
calcification gate tightens as the simulation runs.

## The species portfolio

Community composition is state, not a constant — `branch_frac` shifts
with bleaching (massive-selective mortality) and recruitment:

| Functional group | Share | Extension | Role |
|---|---|---|---|
| Acropora branching | 0.35 | 0.15 m/yr | framework_fast |
| Acropora tabular | 0.20 | 0.12 | framework_fast |
| Porites massive | 0.20 | 0.012 | framework_slow |
| Pocillopora | 0.10 | 0.06 | wave_crest |
| mixed recruits | 0.10 | 0.05 | successional |
| Millepora | 0.05 | 0.03 | secondary |

`genet_select` reweights shares toward fast framework stock;
`portfolio_growth_rate` converts the weighted extension mean into a
cover-growth multiplier (≈1.8× at the default mix).

## The honesty layer

The system's defining feature is that it **refuses to fabricate**:

- Combined interventions are labeled **SCENARIO**, never silently
  blended into predictions.
- Local gain is never extrapolated to a global claim without an audit.
- "400%" is reported as an **audited pathway with explicit bounds**:
  the analytic seeding rate (~3 daughters/generation → goal ~92 yr) is
  labeled an **upper bound**; the natural explicit-network measured rate
  (0.17 daughters/gen → **8.7% of goal in 200 yr**) showed natural
  connectivity cannot carry the goal. The closure is measured, not
  assumed — `--assisted` ensemble-measures program-directed larval
  seeding in the same explicit network: **2.95 daughters/gen at full
  effort over a 32-cell working set** (multiplication threshold crossed,
  goal at ~93 yr, marginal cost 0.58× the direct pipeline).
  Bottleneck attribution names which measurable quantity binds
  (pelagic survival 0.5%, establishment 10%, self-recruit 35%, spawn
  gate, threshold) and the field instrument that would measure it
  (parentage assays, settlement arrays, recruitment surveys).
- Only mature, self-seeding, net-accreting sites count toward the
  goal — "restored" ≠ "reef".
- Every headline output carries a trust tier in `--evidence`
  (**FIT** = calibrated, **LITERATURE** = published value,
  **DERIVED** = computed from trusted inputs, **ASSUMED** = free
  parameter, **SCENARIO** = what-if), 16 outputs graded, each with its
  dominant uncertainty and upgrade path.
- Ensemble results are reported as **ranges**, never single draws.
- Every report exposes its machinery: the lever search prints its full
  **search trace** (each kept/rejected move with index deltas), the
  network reports name the **exact dispersal chain** and per-site
  stage/export, the cost curve prints its **experience-curve formula**
  before the spend table, and the simulated run audits its own
  **pipeline stages** (span vs nominal, per-stage billing, gate waits).

## Verified results (see ProjectGoal.md for the full table)

- Default site completes the pipeline in **10.25 yr / $358,770** —
  66.7% coral cover, NEC +5.8 kg/m²/yr, self-seeding.
- 8-seed ensemble: cover 73.6% ± 2.9 at 30 yr, 8/8 sites mature.
- Literature benchmark: 17/17 observables inside documented envelopes
  (incl. the Reef-Star pace envelope and the Apo Island MPA cascade).
- Goal audit: natural connectivity cannot carry the goal (8.7% in
  200 yr at any budget); **assisted connectivity measured in the explicit
  network crosses the multiplication threshold** — 2.95 d/g at full
  effort over a 32-cell working set, 16× baseline in 200 yr, goal at
  ~yr 93, marginal cost 0.58× the direct pipeline (`--assisted`).
- M1 data feed live: `--fetch` pulls real NOAA Coral Reef Watch SST
  for any reef gridpoint — verified on Lizard Island, GBR (31 annual
  rows, 1996-2026, fitted +0.025 °C/yr).
- Selftest: **81/81** checks with per-step conservation invariants.

## The operational pipeline (what each stage actually does)

Every stage carries four layers of detail in `--plan` — nominal spec,
the method, the materials used, and the exact state mechanics:

| # | Stage | Dur (nom) | $/m² | Gate | Method / uses |
|---|---|---|---|---|---|
| 1 | SURVEY | 0.5 y | 2.0 | site grazers ≥30 g/m² | refugia/grazers/WQ/conn scoring; temp loggers, diver transects |
| 2 | NURSERY | 1.0 y | 8.0 | ≥6 genets stocked | ex-situ fragment + IVF larval grow-out; trays, genotyped stock |
| 3 | SUBSTRATE | 0.5 y | 5.0 | CCA ≥15% | rubble stabilization (Reef-Star modules), CCA inoculant → CCA +0.10/yr, complexity +0.25/yr |
| 4 | OUTPLANT | 0.5 y | 15.0 | ≥5 colonies/m² | genet-tagged epoxy-mounted fragments → +8/m²/yr, cover floor 5% |
| 5 | BALANCE | 1.0 y | 3.0 | fish ≥30 g/m² OR algae ≤15% | herbivore security: no-take patrols, urchin augmentation |
| 6 | GROWTH | 2.0 y | 1.5 | NEC>0 for 2 consecutive yr | carbonate-budget monitoring |
| 7 | SEEDING | 2.0 y | 1.0 | cover ≥40% + spawning observed | spawn windows, settlement arrays → `mature=True` at completion |
| 8 | SCALE | 1.0 y | 0.5 | larval export mapped | parentage assays → daughters via kernel |
| 9 | COMPLETE | — | — | audited net-accreting system | counts toward the 400% goal |

`--plan` also prints the **field manifest** — every quantity computed
from the site spec × the gates (default 1-ha site): 300 kg of grazer
biomass to pass SURVEY; 50,000 epoxy-mounted fragments to clear the
Allee gate (4,167 frags/genet across 12 genets); 1,500 m² of CCA crust
for SUBSTRATE; 4,000 m² of live coral → 400 larvae/yr export for
SEEDING. Stages 2–4 are the labor peak — the cost curve reflects it.

Stage billing is continuous: `cost_m2 × learning × area / dur_yr` per
year *while the stage runs* — a stage holding at its gate still burns
budget. `learning` decays ×0.92 per completed stage (floored at 0.5).

## Site survey — the six candidates

`--survey` scores a documented candidate portfolio on the selection
formula (`0.30·thermal + 0.25·grazers + 0.20·water + 0.10·conn +
0.10·expos + 0.05·nurs`), prints the per-candidate sub-score
breakdown, then runs 2 seeds each: REFUGIA (cold-buffered, grazers
50), LAGOON (sheltered, silty), CREST (exposed, grazers 55),
MARGINAL (warm, eutrophic), REMOTE (pristine but isolated),
NURSERY (seagrass-adjacent). Under `--scenario` the climate anomaly is
superimposed on each candidate — selection answers "best under THIS
future".

## Within-site zonation

`--zones` splits the hectare into 4 coupled zone twins — the
"well-mixed site" limitation made explicit:

| Zone | Depth | Exposure | Sediment | Turbidity | DIN | Area |
|---|---|---|---|---|---|---|
| FORE-REEF | 12 m | 0.2 | 3 mg/L | 1.5 NTU | 0.4 µM | 25% |
| REEF-FLAT | 3 m | 0.3 | 8 | 2.5 | 0.8 | 25% |
| CREST | 1.5 m | 0.9 | 4 | 2.0 | 0.5 | 25% |
| BACK-REEF | 6 m | 0.4 | 10 | 3.5 | 1.2 | 25% |

Each zone runs its own pipeline; larval exchange is panmictic
(within-site distances ≪ dispersal scale → equal shares of total
export). Zone divergence is real signal: the crest and the flat answer
the same program differently.

## Closing the gap — assisted connectivity

The measured-versus-derived reconciliation showed natural connectivity
cannot carry the 400% goal: larvae that survive the pelagic phase
(~0.5%) and then establish (~10%) are too few, and no budget changes
ocean physics. The program's answer is the documented SECORE-style
pathway — **do the transport yourself**:

1. **Collect** — intercept a fraction (`assisted_frac`) of each mature
   site's larval export *before* the pelagic bottleneck, at spawn time.
2. **Rear + transport** — ex-situ rearing and vessel delivery survive
   ~30% of collected larvae, versus 0.5% pelagic — a **60× bypass** of
   the binding bottleneck (SCENARIO value, pilot-measurable).
3. **Seed prepared cells** — delivery targets a limited working set of
   cells (nearest first), because a real program's deployment capacity
   is finite; establishment onto prepared substrate uses the same 10%
   fraction as natural recruitment (conservative).
4. **Pay** — operations bill continuously per source-year at full
   effort ($75k/yr SCENARIO — order-of-magnitude SECORE-style ops).

What the ensemble measurement (`--assisted`) shows:

| effort | working set | measured d/g | marginal $/colonized site |
|---|---|---|---|
| 0.0 (natural) | — | 0.17 | — |
| 0.25 | 8 cells | 0.34 | $436k |
| 0.5 | 16 cells | 1.09 | $274k |
| 1.0 | 32 cells | **2.95** | **$204k** |

- **d/g = 1.0 is the multiplication threshold**: above it the network
  compounds exponentially; below it seeding is additive labor.
- The cheapest crossing costs **0.58× the direct-restoration pipeline**
  per established site — and every colonized site becomes a new
  collection source, compounding further.
- The dose-response is **not monotone in effort**: full interception
  starves the sources' own natural recruitment, and spreading a fixed
  larval budget over too many target cells dilutes below the
  establishment threshold. The operating point must be measured
  (ensemble, 3 seeds — single realizations are noise), not guessed.
- What remains assumed: transport survival 0.30, establishment 0.10,
  and the ops cost are SCENARIO values. Unlike pelagic survival — a
  fixed property of the ocean — these are **program-design parameters**:
  a single costed pilot season (tagged-larva transport trials +
  settlement arrays) measures them directly.

This converts the project's binding uncertainty into a budget line.
The question is no longer "does the ocean connect reefs fast enough?"
(unmeasurable without years of field work, and the answer is no) but
"what does seed delivery cost, and does it beat 0.58× the pipeline?"
— a question a restoration program can actually answer.

## What every timestep computes — the exact order

The model is not a black box: `step(dt)` runs a fixed 8-part sequence,
printed live in `--plan` under "MODEL LOOP" (see overview.md for the
full ordering detail).

`--plan` and `--simulate` also print **THE MATH** — a 12-group equation
sheet with the run's live numbers substituted inline at every step:
ENVIRONMENT (SST/omega/depth/keep-up/DIN/PAR/cal), CONSUMERS (K_fish,
K_urchin, graze_eff, K_pred — each logistic with r and K shown),
CARBONATE (G, E, NEC, standing framework), CORAL (K_cover, the full
r_cover decomposition), RECRUITMENT (supply → settlers → all five
filters → recruits), COMPETITION (algae r, grazing term, lock-amplified
cc, hysteresis params), STRESSORS (DHW window + all four event
probabilities AND their hit formulas), MEMORY (every decay rule),
PIPELINE + ECON (stage billing formula + learning factor + lever
spend), SEEDING (export + spawn_factor), ADAPTIVE (the 9 closed-loop
rules with live trigger values when the lever is on), ACCOUNTING
(H′, GPP, the conservation clamp).

Example lines: `SST(t) = 28.00 + 0.020·10.25 − 0.11 = 28.09 °C`,
`NEC = G−E = 7.10−1.27 = +5.84 kg/m²/yr`, `p_disease =
0.100·(1+1.5·exp(−inf/4y)) = 0.100/yr`. The GUI info overlay carries
the same list as "THE MATH" page; the REEF HUD shows the derived `cal`
and `graze` diagnostics alongside the raw state.

## How the seeding starts — the exact sequence

`--plan` prints this as a numbered procedure with the run's live numbers:

1. **Prereq** — the SEEDING stage gate passes: coral cover ≥40%
   (verified at stage completion, not on entry).
2. **Production** — `mature=True` flips the site into a larval source;
   export pool = `0.1 × coral_cover` per m²/yr (halved while
   `bleach_growth_supp` is active).
3. **Timing** — export × `spawn_factor(SST)`: 0.4→1.0 as SST approaches
   MMM=29 °C; mass spawning pulses in the warm season.
4. **Transport** — pelagic survival 0.5% to competent sites; 10% of
   arrivals establish; 35% self-recruits to the source.
5. **Arrival** — network kernels (1-D plume or 2-D areal
   advection–diffusion) deliver `larvae_in_m2`, consumed into the next
   step's settlement pool.
6. **Settlement** — `supply × (1 + 4·CCA_effective) × (1 + 49·IVF)`:
   CCA is *the* settlement cue; algal lock degrades it by 40% at full
   hysteresis.
7. **Filters** — sediment >10 mg/L penalizes exponentially; complexity
   shelters recruits (0.6+0.4·cx); low omega weakens cues (0.6+0.4·ok);
   recruit mortality 90%; fertilization ×(d/5)² fails below the Allee
   density of 5 colonies/m².
8. **Daughters** — arrivals crossing 0.005/m² colonize new cells; a
   daughter matures after ~8 yr → daughters/gen.

The measured chain is what makes the 400% question honest: a mature
site exports ~0.068 larvae/m²/yr → ~685/yr on the default site →
~0.17 net daughters/gen measured by the explicit network (vs ~3.0
analytic upper bound — see `--feasibility`).

## The 13 intervention levers

Each lever is a priced, bounded effort level [0,1] — GUI sliders and
`--maximize` write the same `Intervention` object:

microfragmentation ($3.00/m²/yr: +300% cover growth above Allee),
grazer_boost ($1.00: +200 g/m² equiv grazing, ×3 fish ceiling),
cca_inoculate ($0.50: faster CCA recovery, +20% cap),
ivf_seed ($2.00: settlement ×50), nutrient ($0.50: +50% calcification),
density ($2.00: +5 colonies/m² equiv), heat_rescue ($4.00: −60%
bleach mortality), genet_select ($0.50: +0.5 °C thermal optimum/MMM),
fast_track ($0.50: SUBSTRATE+BALANCE banked during NURSERY),
adaptive ($1.50: 9 closed-loop trigger rules), urchin ($1.50: +150
g/m² equiv + raised guild ceiling), probiotic ($2.00: −60% disease
mortality), mpa ($0.75: +50% fish/predator ceilings).

## Engineering guarantees (why you can trust the numbers)

- **Deterministic per seed** — `random.Random(seed)`; every `step()`
  draws events, so dt is part of the realization. The GUI steps at
  dt=0.25 to replay `--plan` exactly (verified: identical end state).
- **RNG discipline** — all `self.rng` draws live in `step()` and
  network founding; `sst()` memoizes per-step; display and equation
  paths read recorded forcings only — rendering cannot perturb a
  realization.
- **Validated construction** — `SiteSpec.__post_init__` rejects
  non-finite/≤0 area; derived specs are built with
  `dataclasses.replace()` only (two field-drift bugs were fixed this
  way and are now selftest-guarded).
- **Abandonment discipline** — no stage can sink budget forever: a
  gate unmet past 3x nominal duration writes the site off and billing
  stops (a statically-failing SURVEY site loses $56k, not $1M). The
  `--guarantee` report measures the connectivity-independent floor:
  guaranteed km2 of self-seeding reef per budget, with multiplicative
  connectivity strictly as upside.
- **Graceful CLI** — every flag validates its range with a clean error
  (`--years ≥0`, `--simulate/ensemble ≥1`, `--lhs/deep ≥2`, scenario
  choices, calibration CSV schema).
- **81-check selftest** — formula correctness, conservation audits,
  monotonicity, refusal logic, regression guards for every bug ever
  fixed, display-layer smoke checks, and the parser-build regression.

## What it is NOT

- Not a prediction engine for a specific reef — parameters are
  literature means until `--calibrate` is fed real site data. The SST
  feed is live (`--fetch` downloads real NOAA Coral Reef Watch
  gridpoint histories); benthic cover feeds (Allen Coral Atlas /
  MERMAID) remain the user's to append.
- Not a promise that 400% is achievable — the audit shows natural
  connectivity cannot deliver it at any budget, while assisted
  connectivity crosses the multiplication threshold at SCENARIO
  transport-survival/cost values. Whether those values hold is a
  one-pilot-season measurement, now a program-design question rather
  than an irreducible uncertainty.
- Not dependent on third-party packages — pygame is the only optional
  dependency, and only for the dashboard.
