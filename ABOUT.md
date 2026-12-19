# About — CR.py Coral Reef Digital Twin

## What it is

CR.py is a **digital twin of a coral reef restoration program**: a
site-level ecological simulator, a gated 9-stage restoration pipeline, a
larval-dispersal network, a cost engine, an audit layer, and a tabbed GUI
dashboard — all in one standalone file.

It implements the mission in `ProjectGoal.md`: cultivate and seed coral
reefs for maximum growth and sustained ecosystem balance, with the
ambitious target of multiplying living reef area by 400% at the fastest
rate *honestly* possible.

## The honest biology

The model is built on real mechanisms, not correlations:

- **Corals are animals farming algae.** Net growth = holobiont energy
  surplus → CaCO₃ accretion, bounded by light (Beer–Lambert PAR through
  the water column), temperature (Q10 performance curve up to the
  bleaching threshold), and aragonite saturation (Ω_arag).
- **A reef grows only if NEC > 0** — net ecosystem calcification minus
  bioerosion. Herbivores are the difference: they suppress the macroalgae
  that otherwise outcompete recruits. Ecosystem balance is an explicit
  state variable, not a narrative.
- **Outplanting alone cannot tile a million km²** — labor and cost are
  honestly bounded. The only multiplicative path is *connectivity*:
  restored sites mature into larval sources that seed new sites — a
  branching process capped by available substrate.
- **Disturbance is first-order**: degree-heating-weeks drive bleaching
  (with post-bleach growth suppression, disease pressure, and symbiont
  shuffling toward thermal tolerance), storms scatter rubble and inject
  nutrient pulses, COTS outbreaks amplify under DIN enrichment, algal
  dominance accumulates phase-shift lock, Ω declines on acidification
  trends, sea level rises — and net accretion partially keeps up
  ("keep-up vs give-up" reef dynamics).

## The honesty layer

The system's defining feature is that it **refuses to fabricate**:

- Combined interventions are labeled **SCENARIO**, never silently blended
  into predictions.
- Local gain is never extrapolated to a global claim without an audit.
- "400%" is reported as an **audited pathway with explicit bounds**:
  the analytic seeding rate (~3 daughters/generation → goal ~92 yr) is
  labeled an **upper bound**; the explicit-network measured rate
  (0.17 daughters/gen → **8.7% of goal in 200 yr**) is the lower bound.
  Bottleneck attribution names which measurable quantity binds
  (pelagic survival, establishment threshold) and the field instrument
  that would measure it.
- Only mature, self-seeding, net-accreting sites count toward the goal —
  "restored" ≠ "reef".
- Every headline output carries a trust tier in `--evidence`
  (FIT / LITERATURE / DERIVED / ASSUMED / SCENARIO) with its dominant
  uncertainty and upgrade path.
- Ensemble results are reported as **ranges**, never single draws.

## Verified results (see ProjectGoal.md for the full table)

- Default site completes the pipeline in **10.25 yr / $358,770** —
  66.7% coral cover, NEC +5.8 kg/m²/yr, self-seeding.
- 8-seed ensemble: cover 73.6% ± 2.9 at 30 yr, 8/8 sites mature.
- Literature benchmark: 17/17 observables inside documented envelopes
  (incl. the Reef-Star pace envelope and the Apo Island MPA cascade).
- Goal audit: analytic upper bound reaches 5× at ~93 yr; measured
  connectivity does **not** (unreachable at any budget) — connectivity
  measurement is the binding uncertainty, and each bottleneck names its
  field remedy.

## What it is NOT

- Not a prediction engine for a specific reef — parameters are literature
  means until `--calibrate` is fed real site data (machinery built;
  awaiting NOAA CRW / Allen Coral Atlas / MERMAID feeds).
- Not a promise that 400% is achievable — the audit currently bounds it
  between "reachable via connectivity" and "unreachable at measured
  dispersal rates". Which bound is closer is an empirical question the
  model makes measurable.
- Not dependent on third-party packages — pygame is the only optional
  dependency, and only for the dashboard.
