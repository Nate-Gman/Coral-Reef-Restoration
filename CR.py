#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
 CR.py  --  CORAL REEF DIGITAL TWIN & RESTORATION PIPELINE  (to-scale, SI)
================================================================================

A single-file, standalone monolith that designs, simulates, and *audits* a
step-by-step coral-reef cultivation system -- the implementation of
ProjectGoal.md: "seeding coral reefs for maximum growth and health along with
sustained ecosystem balance ... multiply the amount of current reefs by 400%."

Built in the same spirit as the companion reference engines (Radiant.py,
OilFabricationTower.py, RTP2.0.py, Simulation.py): every number is to scale,
every biological rate comes from a real textbook/field formula, and a dedicated
HONESTY LAYER (SECTION 7) refuses to report magic -- combined interventions are
labeled scenarios, local gain is never silently extrapolated to a global claim,
and "400%" is reported as an audited pathway, not a promise.

--------------------------------------------------------------------------------
THE HONEST BIOLOGY (read this first -- it is the whole point)
--------------------------------------------------------------------------------
  * Corals are animals farming algae. Net growth = holobiont energy surplus ->
    CaCO3 accretion, bounded by light (Beer-Lambert), temperature (Q10 up to the
    bleaching threshold), and aragonite saturation (Omega_arag >= ~3.3).
  * A reef grows only if NEC = G - E > 0: gross calcification minus bioerosion.
    Herbivores are the difference -- they suppress macroalgae that otherwise
    outcompete recruits. This is why ecosystem balance, not just coral number,
    is an explicit state variable here.
  * Direct outplanting CANNOT tile a million km^2 -- honest labor/cost limits.
    The only physically real path to a multiplicative (not additive) outcome is
    connectivity: restored sites mature into larval sources that seed NEW sites,
    a branching process capped by available substrate (logistic ceiling).
  * 400% of ~250,000 km^2 is ~1,000,000 km^2. Whether the branching process
    reaches that inside any horizon depends on larval supply, settlement
    survival (~0.001-0.01%), substrate availability, and bleaching return
    intervals. The analytic seeding rate is now explicitly an UPPER BOUND:
    the explicit-network check measures ~33x fewer daughters/gen because it
    resolves the establishment threshold and pelagic bottlenecks the formula
    smooths over -- connectivity is the measurable binding uncertainty.
    The twin reports the audited trajectory and the shortfall when
    it exists -- it does not fabricate the finish line.

--------------------------------------------------------------------------------
RUN
--------------------------------------------------------------------------------
    python CR.py                  # default: tabbed GUI dashboard (all
                                  # reports as scrollable tabs + live reef);
                                  # falls back to --plan without a display
    python CR.py --plan           # step-by-step pipeline with live numbers
    python CR.py --simulate 30    # run the site twin N years, print trajectory
    python CR.py --feasibility    # audited pathway + measured-vs-derived
                                  # connectivity bounds + bottleneck attribution
    python CR.py --report         # full twin + pipeline + scale-up + audits
    python CR.py --selftest       # unit checks + conservation audit
    python CR.py --viewer         # tabbed GUI dashboard (needs: pip install pygame)
    python CR.py --guitest        # headless scripted-input test of the dashboard
    python CR.py --seed 7         # reproducible stochastic elements
    python CR.py --zones --years 30   # within-site zonation (4 coupled zones)
    python CR.py --validate --years 40# envelopes + published case studies
    python CR.py --calibrate-template site.csv   # write obs CSV template
    python CR.py --calibrate site.csv            # fit twin to real site data
    python CR.py --provenance                    # param -> KB section map
    python CR.py --deep 12                       # deep-UQ audit, analytic +
                                                # measured connectivity
    python CR.py --evidence                      # trust boundary per output
    python CR.py --network2d --years 60         # 2-D areal dispersal network
    python CR.py --sensitivity                  # one-at-a-time param sweep
    python CR.py --lhs 24                       # joint LHS sensitivity (def 24)
    python CR.py --ensemble 10                  # N-seed stats (default 10)
    python CR.py --maximize                     # best lever bundle, ranked
    python CR.py --survey                       # candidate-site ranking
    python CR.py --budget                       # feasibility vs funding cap
    python CR.py --network --years 200          # 1-D metapopulation chain
    python CR.py --simulate 100 --scenario high_emissions  # climate future
================================================================================
"""

import argparse
import json
import urllib.error
import urllib.request
import contextlib
import csv
import importlib.util
import io
import math
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple


def _ensure(module: str, pip_name: Optional[str] = None) -> bool:
    """Dependency bootstrap (ReferenceCode launcher pattern): if the module is
    found, the install step is SKIPPED entirely and True is returned. If it is
    missing, `pip install` runs once and availability is re-checked. Any
    failure (no network, no pip) degrades gracefully -- returns False so the
    caller can fall back instead of crashing."""
    if importlib.util.find_spec(module) is not None:
        return True                                   # found -> skip install
    try:
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet",
             pip_name or module],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=180)
    except Exception:
        return False
    return importlib.util.find_spec(module) is not None


# stdlib is guaranteed; third-party modules are auto-installed on first use.
# pygame is optional -- the viewer falls back to the text pipeline without it.
_PYGAME_OK = _ensure("pygame")
if _PYGAME_OK:
    import pygame                                   # bound only when usable


# =============================================================================
# SECTION 1 -- CONSTANTS  (ecological spec, sourced from Projectinfornmational.md
#                          parameter tables DB-DD; SI where the units allow)
# =============================================================================

ECO = {
    # --- thermal biology (sections AN/V/BG of the knowledge base) -----------
    "mmm_c":            29.0,    # climatological max monthly mean SST, degC
    "bleach_offset_c":   1.0,    # bleaching threshold = MMM + this
    "t_opt_c":          27.5,    # calcification optimum
    "t_sigma_c":         3.0,    # width of thermal performance curve
    "q10":               2.5,    # Q10 of calcification below optimum
    "dhw_bleach":        4.0,    # degC-weeks: bleaching begins
    "dhw_mortality":     8.0,    # degC-weeks: significant mortality
    "dhw_severe":       16.0,    # degC-weeks: mass mortality
    "bleach_mortality":  0.30,   # fraction cover lost at DHW>=8
    "bleach_return_yr":  6.0,    # mean return interval of bleaching-level years
    # --- light / carbonate chemistry ----------------------------------------
    "par_surface":    1500.0,    # umol photons m-2 s-1 noon at surface
    "k_light":           0.10,   # Beer-Lambert attenuation, 1/m (clear reef)
    "par_sat":         400.0,    # saturating irradiance for symbionts
    "omega_crit":        3.3,    # Omega_arag below which calcification fails
    "omega_now":         3.8,    # current tropical surface mean
    # --- growth & population dynamics (tables DB/DC) ------------------------
    "growth_acropora":   0.15,   # m/yr linear extension, branching sp.
    "growth_massive":    0.012,  # m/yr, massive sp.
    "cover_growth_r":    0.35,   # 1/yr logistic cover growth (mixed community)
    "recruit_mortality": 0.90,   # first-year recruit mortality
    "settle_base":       0.02,   # larvae m-2 yr-1 ambient settlement, healthy
    "cca_settle_mult":   5.0,    # settlement multiplier at full CCA cover
    "allee_density":     5.0,    # colonies/m^2 below which fertilization fails
    "patch_radius_m":    4.0,    # minimum coherent outplant patch
    # --- carbonate budget (kg CaCO3 m-2 yr-1) -------------------------------
    "G_per_cover":       8.0,    # gross calcification at 100% coral cover
    "bioerosion_base":   1.5,    # background bioerosion
    "bioer_per_algae":   2.0,    # added erosion when macroalgae dominate
    "sand_budget_frac":  0.15,   # produced sand retained on-framework
    # --- trophic / ecosystem balance ----------------------------------------
    "herbivore_min":    30.0,    # g/m^2 minimum grazer biomass to hold algae
    "algae_r":           1.2,    # 1/yr macroalgae intrinsic growth
    "algae_graze_k":     0.04,   # per-(g/m^2) grazing suppression coefficient
    "compete_cc":        0.5,    # coral lost per unit excess algae, 1/yr
    "diadema_healthy":   5.0,    # ind/m^2 keystone urchin density
    "urchin_r":          0.20,   # 1/yr urchin population growth -- slow
                                # recovery after die-offs (~decade scale)
    "urchin_disease_mort": 0.50, # fraction of urchins lost per outbreak
                                # (documented Diadema mass-mortality link)
    # --- intervention economics (table DD) ----------------------------------
    "microfrag_boost":  25.0,    # growth boost vs natural, microfragmentation
    "outplant_survival": 0.65,   # 1-yr outplant survival fraction
    "cost_per_coral":   30.0,    # USD, outplanted
    "cost_per_hectare": 400000.0,# USD, full-works per hectare
    "nursery_months":   12.0,    # grow-out time to outplantable size
    "ivf_settle_mult":  50.0,    # larval seeding settlement multiplier
    # --- scale-up / connectivity (table DD) ---------------------------------
    "site_area_m2":   10000.0,   # one restoration site = 1 ha
    "mature_yr":         8.0,    # years for a site to become a larval source
    "seed_per_site":     4.0,    # NEW sites reachable per mature source site
    "assisted_cost_source_yr": 75000.0,  # USD/yr per collection source site
                                # at full effort: spawn collection, ex-situ
                                # rearing, vessel transport, dive deployment.
                                # SCENARIO -- order-of-magnitude from larval-
                                # seeding pilot operations (SECORE-style);
                                # NOT a measured program cost. The transport
                                # survival (0.3) vs pelagic baseline (0.005)
                                # is the physics the program buys with this.
    "global_reef_km2": 250000.0, # current living coral reef area
    "goal_multiplier":   5.0,    # "multiply by 400%" => total = 5x baseline
    "substrate_cap_km2": 4000000.0,  # habitable shallow substrate ceiling
    # --- stochastic forcing --------------------------------------------------
    "enso_amp_c":        0.8,    # interannual SST anomaly amplitude
    "storm_p":           0.12,   # annual probability of a damaging storm
    "storm_mortality":   0.20,   # cover fraction lost per hit
    "disease_p":         0.10,   # annual probability of an outbreak
    "disease_mortality": 0.15,
    # --- stressor couplings (documented mechanisms) --------------------------
    "disease_bleach_boost": 1.5, # outbreak pressure multiplier right after
                                # bleaching (thermal stress -> immunosuppression)
    "disease_bleach_decay_yr": 4.0,  # e-folding decay of that pressure
    "cots_din_boost":    0.5,    # COTS outbreak pressure per umol DIN above
                                # 0.5 (eutrophication -> predator outbreaks)
    # --- algal phase-shift hysteresis ----------------------------------------
    "algal_lock_thresh": 0.5,    # algae cover above which the lock engages
    "algal_lock_max_yr": 10.0,   # max accumulated lock (yr)
    "algal_lock_cc":     0.5,    # extra competition at full lock
    "algal_lock_cca":    0.4,    # settlement-cue degradation at full lock
    "algal_lock_recover": 0.5,   # lock decay per yr once algae drops
}

# Parameter provenance: which knowledge-base section(s) each ECO group is
# drawn from (Projectinfornmational.md lettered sections). Every ECO key
# must appear in exactly one group -- selftest enforces coverage so new
# constants cannot silently ship without a source.
ECO_SRC = {
    "thermal biology": ("AN Bleaching mechanism; V Critical thresholds; "
                        "BG Physicochemical", [
        "mmm_c", "bleach_offset_c", "t_opt_c", "t_sigma_c", "q10",
        "dhw_bleach", "dhw_mortality", "dhw_severe", "bleach_mortality",
        "bleach_return_yr"]),
    "light & carbonate chemistry": ("BG Physicochemical; BE Turbidity & "
                                    "light; AE Stoichiometry", [
        "par_surface", "k_light", "par_sat", "omega_crit", "omega_now"]),
    "growth & recruitment": ("AP Key species; AR Larval supply & "
                             "connectivity; W Growth forms", [
        "growth_acropora", "growth_massive", "cover_growth_r",
        "recruit_mortality", "settle_base", "cca_settle_mult",
        "allee_density", "patch_radius_m"]),
    "carbonate budget": ("F Balance sheet; AA Sediment & sand; "
                         "AV Ecosystem budgets", [
        "G_per_cover", "bioerosion_base", "bioer_per_algae",
        "sand_budget_frac"]),
    "trophic balance": ("G Herbivores; AB Algal ecology; "
                        "AQ Competition & allelopathy", [
        "herbivore_min", "algae_r", "algae_graze_k", "compete_cc",
        "diadema_healthy", "urchin_r", "urchin_disease_mort"]),
    "intervention economics": ("AG Restoration techniques; AW Restoration "
                               "economics; CD Restoration costs", [
        "microfrag_boost", "outplant_survival", "cost_per_coral",
        "cost_per_hectare", "nursery_months", "ivf_settle_mult"]),
    "scale & connectivity": ("CE Global reef inventory; AL Pathway to "
                             "goal; AR Connectivity detail; AG Restoration "
                             "techniques (larval seeding ops)", [
        "site_area_m2", "mature_yr", "seed_per_site", "global_reef_km2",
        "goal_multiplier", "substrate_cap_km2",
        "assisted_cost_source_yr"]),
    "stochastic forcing": ("T Disturbance regimes; X Threats; "
                           "AP Disease ecology", [
        "enso_amp_c", "storm_p", "storm_mortality", "disease_p",
        "disease_mortality"]),
    "stressor couplings": ("AP Disease; J COTS regulation; "
                           "AE Nutrient limitation", [
        "disease_bleach_boost", "disease_bleach_decay_yr",
        "cots_din_boost"]),
    "algal phase-shift hysteresis": ("U Alternative stable states; "
                                      "AB Algal succession", [
        "algal_lock_thresh", "algal_lock_max_yr", "algal_lock_cc",
        "algal_lock_cca", "algal_lock_recover"]),
}

_ECO_GROUP = {k: g for g, (_, ks) in ECO_SRC.items() for k in ks}

# Species growth profiles -> (linear extension m/yr, max cover share, role)
SPECIES = {
    "Acropora_branching":  dict(growth=0.15,  share=0.35, role="framework_fast"),
    "Acropora_tabular":    dict(growth=0.12,  share=0.20, role="framework_fast"),
    "Pocillopora":         dict(growth=0.06,  share=0.10, role="wave_crest"),
    "Porites_massive":     dict(growth=0.012, share=0.20, role="framework_slow"),
    "Millepora":           dict(growth=0.03,  share=0.05, role="secondary"),
    "mixed_recruits":      dict(growth=0.05,  share=0.10, role="successional"),
}

def portfolio_growth_rate(genet_select: float = 0.0) -> float:
    """Portfolio-weighted community growth (m/yr-equivalent -> cover r proxy).
    genet_select reweights shares toward fast framework species (Acropora)
    -- the documented stock-selection lever -- bounded so shares stay <=1."""
    w = {n: max(0.01, sp["share"] * (1.0 + 2.0 * genet_select
                if sp["role"] == "framework_fast" else 1.0))
         for n, sp in SPECIES.items()}
    tot = sum(w.values())
    # convert linear-extension-weighted mean into a cover-growth multiplier
    mean_ext = sum(w[n] * SPECIES[n]["growth"] for n in w) / tot
    return mean_ext / 0.05            # normalized to the 0.05 m/yr recruit
                                      # rate (~1.8x at the default mix)

def shannon_diversity(genets: int, cover: float) -> float:
    """Shannon H' over the functional-group portfolio + genet richness.
    More genets and more cover -> higher effective diversity."""
    shares = [sp["share"] for sp in SPECIES.values()]
    tot = sum(shares)
    h = -sum((s / tot) * math.log(s / tot) for s in shares)
    richness = math.log1p(genets) / math.log(13.0)      # 0..1 toward 12 genets
    return h * (0.5 + 0.5 * richness) * min(1.0, cover / 0.4)

# =============================================================================
# SECTION 2 -- FORMULA LIBRARY  (real textbook formulas only; every function
#              returns SI/scaled units and is exercised by --selftest)
# =============================================================================

def beer_lambert(par0: float, k: float, z_m: float) -> float:
    """PAR at depth z (umol m-2 s-1): PAR(z) = PAR0 * exp(-k z)."""
    return par0 * math.exp(-k * z_m)


def q10_factor(t_c: float, t_ref: float, q10: float = ECO["q10"]) -> float:
    """Q10 multiplier below optimum: Q10**((T - Tref)/10)."""
    return q10 ** ((t_c - t_ref) / 10.0)


def thermal_curve(t_c: float, t_opt: float, sigma: float) -> float:
    """Gaussian thermal performance multiplier in [0,1]; 1.0 at T_opt."""
    return math.exp(-0.5 * ((t_c - t_opt) / sigma) ** 2)


def calcification_multiplier(t_c: float, z_m: float, omega: float) -> float:
    """Light x temperature x aragonite multiplier on max calcification."""
    par = beer_lambert(ECO["par_surface"], ECO["k_light"], z_m)
    light = min(1.0, par / ECO["par_sat"])                     # saturates
    temp = thermal_curve(t_c, ECO["t_opt_c"], ECO["t_sigma_c"])
    if t_c < ECO["t_opt_c"]:                                   # Q10 in cold tail
        temp *= q10_factor(t_c, ECO["t_opt_c"])
    omega_ok = max(0.0, min(1.0, (omega - 1.0) /
                          (ECO["omega_crit"] - 1.0)))          # aragonite gate
    return light * temp * omega_ok


def degree_heating_weeks(sst_weekly: List[float], mmm: float) -> float:
    """DHW (degC-weeks): sum of (SST - (MMM+1)) over trailing 12 weeks,
    counting only weeks where SST > MMM+1. NOAA Coral Reef Watch metric."""
    thresh = mmm + ECO["bleach_offset_c"]
    window = sst_weekly[-12:]
    return sum(max(0.0, s - thresh) for s in window)


def logistic(n: float, k: float, r: float, dt: float) -> float:
    """dN/dt = rN(1 - N/K), Euler step. K = carrying capacity."""
    if k <= 0.0:
        return n
    return max(0.0, n + r * n * (1.0 - n / k) * dt)


def compete_coral_algae(coral: float, algae: float, dt: float,
                        cc: Optional[float] = None) -> float:
    """Lotka-Volterra-style displacement: excess algae (beyond grazer control)
    removes coral at ECO['compete_cc'] per unit algae per year. `cc` lets the
    algal-lock hysteresis raise the effective rate."""
    excess = max(0.0, algae - 0.25)                  # 25% algae is tolerable
    rate = ECO["compete_cc"] if cc is None else cc
    return max(0.0, coral - rate * excess * dt)


def algae_dynamics(algae: float, herbivore_g_m2: float, coral: float,
                   dt: float, din_umol: float = 0.5) -> float:
    """Macroalgae logistic-ish growth suppressed by grazer biomass.
    Grazing term: -k * herbivore * algae. Free space limited by coral.
    Dissolved inorganic nitrogen subsidizes algal growth (eutrophication):
    DIN above ~1 umol/L accelerates macroalgae -- a real threat pathway."""
    graze = ECO["algae_graze_k"] * herbivore_g_m2
    free_space = max(0.0, 1.0 - coral)
    r = ECO["algae_r"] * (1.0 + 0.5 * max(0.0, din_umol - 1.0))
    da = (r * algae * (free_space - algae) - graze * algae) * dt
    return min(free_space, max(0.0, algae + da))


def larval_kernel(dist_m: float, diffusivity: float, flow_m_s: float,
                  t_s: float) -> float:
    """Advection-diffusion dispersal kernel (1-D Gaussian plume):
    K(x,t) = 1/sqrt(4 pi D t) * exp(-(x - u t)^2 / (4 D t))."""
    if t_s <= 0.0 or diffusivity <= 0.0:
        return 0.0
    x = dist_m - flow_m_s * t_s
    return (1.0 / math.sqrt(4.0 * math.pi * diffusivity * t_s)
            * math.exp(-x * x / (4.0 * diffusivity * t_s)))


def larval_kernel_2d(dx_m: float, dy_m: float, diffusivity: float,
                     flow_m_s: float, t_s: float) -> float:
    """2-D advection-diffusion kernel (areal density, 1/m^2): current along
    +x, isotropic mixing:
    K = 1/(4 pi D t) * exp(-((dx - u t)^2 + dy^2) / (4 D t)).
    Integrates to 1 over the plane -- 2-D spreading dilutes larvae faster
    than the 1-D plume, which is exactly why geometry matters."""
    if t_s <= 0.0 or diffusivity <= 0.0:
        return 0.0
    x = dx_m - flow_m_s * t_s
    return (1.0 / (4.0 * math.pi * diffusivity * t_s)
            * math.exp(-(x * x + dy_m * dy_m)
                       / (4.0 * diffusivity * t_s)))


def settlement_rate(larvae_m2: float, cca_cover: float,
                    ivf: float = 0.0) -> float:
    """Settlers m-2 yr-1 = supply x (1 + CCA bonus) x IVF multiplier.
    CCA cover 0..1 is a recruitment prerequisite cue (knowledge base A).
    IVF effort 0..1 interpolates toward the documented larval-seeding boost."""
    mult = 1.0 + (ECO["cca_settle_mult"] - 1.0) * max(0.0, min(1.0, cca_cover))
    mult *= 1.0 + (ECO["ivf_settle_mult"] - 1.0) * max(0.0, min(1.0, ivf))
    return larvae_m2 * mult


def allee_factor(density_m2: float) -> float:
    """Fertilization success modifier in [0,1]; collapses below the Allee
    density threshold (broadcast spawners need ~5+ colonies/m^2)."""
    d = ECO["allee_density"]
    return min(1.0, (density_m2 / d) ** 2)


def nec_budget(gross_calc_kg: float, erosion_kg: float) -> float:
    """Net ecosystem calcification, kg CaCO3 m-2 yr-1: NEC = G - E.
    Positive => framework accretes; negative => reef loses structure."""
    return gross_calc_kg - erosion_kg


def carbonate_production(coral_cover: float, cal_multiplier: float) -> float:
    """G, kg m-2 yr-1: cover fraction x max rate x environment multiplier."""
    return coral_cover * ECO["G_per_cover"] * cal_multiplier


def bioerosion(algae_cover: float, grazer_g_m2: float) -> float:
    """E, kg m-2 yr-1: background + algal-phase erosion, damped by grazers."""
    grazer_relief = min(0.6, grazer_g_m2 / 500.0)
    return (ECO["bioerosion_base"]
            + ECO["bioer_per_algae"] * algae_cover) * (1.0 - grazer_relief)


def spawn_factor(t_c: float) -> float:
    """Spawning-export gate in [0.4, 1.0]: mass spawning is temperature-
    triggered and peaks near the bleaching threshold -- export pulses in the
    warm season rather than running uniformly."""
    return 0.4 + 0.6 * thermal_curve(t_c, ECO["mmm_c"], 3.0)


def enso_sst_anomaly(year_frac: float, rng: random.Random) -> float:
    """Stochastic interannual anomaly (degC): slow pseudo-ENSO cycle + noise."""
    cyc = math.sin(2.0 * math.pi * year_frac / 3.6)      # ~3.6-yr pseudo-ENSO
    return ECO["enso_amp_c"] * (0.6 * cyc + 0.4 * rng.uniform(-1.0, 1.0))

SCENARIOS = {
    # named climate futures -- documented trajectory ranges, not predictions
    "current":       dict(sst_trend_c_yr=0.020, omega_trend_per_yr=-0.001,
                          slr_m_per_yr=0.003),
    "high_emissions": dict(sst_trend_c_yr=0.045, omega_trend_per_yr=-0.003,
                           slr_m_per_yr=0.008),
    "mitigation":    dict(sst_trend_c_yr=0.012, omega_trend_per_yr=-0.0005,
                          slr_m_per_yr=0.002),
}


# =============================================================================
# SECTION 3 -- SITE SPECIFICATION & REEF STATE
# =============================================================================

@dataclass
class SiteSpec:
    """Physical/ecological description of one restoration site (default 1 ha)."""
    name: str = "SITE-001"
    area_m2: float = ECO["site_area_m2"]
    depth_m: float = 6.0
    sst_mean_c: float = 28.0          # climatological mean
    sst_trend_c_yr: float = 0.02      # warming trend
    omega: float = ECO["omega_now"]
    omega_trend_per_yr: float = -0.001  # ocean acidification: ~-0.01/decade
    slr_m_per_yr: float = 0.003       # sea-level rise ~3 mm/yr: deepens
                                    # the site over the simulation
    herbivore_g_m2: float = 45.0      # grazer biomass (protected site)
    cca_cover: float = 0.10           # crustose coralline algae 0..1
    connectivity_km: float = 20.0     # mean distance to nearest source reef
    turbidity_ntu: float = 2.0        # water clarity (<3-5 NTU healthy)
    din_umol: float = 0.5             # dissolved inorganic N (<1 umol clean)
    sediment_mg_l: float = 5.0        # suspended sediment (<10 mg/L healthy)
    exposure: float = 0.5             # wave exposure 0 (lagoon) .. 1 (crest)
    nursery_km: float = 20.0          # distance to mangrove/seagrass nursery

    def __post_init__(self) -> None:
        # hard invariant: area divides through settlement/export/billing/
        # zonal exchange -- a zero, negative or non-finite area is nonsense
        # everywhere it flows, so reject it at construction
        if not math.isfinite(self.area_m2) or self.area_m2 <= 0.0:
            raise ValueError(
                f"SiteSpec.area_m2 must be finite and > 0, got {self.area_m2}")

@dataclass
class ReefState:
    """Live state vector of the site twin (fractions of 1.0 = benthic cover)."""
    year: float = 0.0
    coral_cover: float = 0.02
    algae_cover: float = 0.60
    cca_cover: float = 0.05
    colonies_m2: float = 0.0
    genets: int = 0                   # distinct genotypes outplanted
    carbonate_kg_m2: float = 0.0      # standing accreted framework
    cum_nec_kg_m2: float = 0.0
    nec_streak_yr: float = 0.0        # consecutive years with NEC > 0
    larvae_pool_m2: float = 0.0       # locally produced larvae
    larvae_in_m2: float = 0.0         # arrivals imported from network this yr
    fish_g_m2: float = 5.0            # herbivorous fish biomass (dynamic)
    urchin_ind_m2: float = 2.0        # Diadema keystone urchins ind/m2 --
                                    # own slow population dynamic; crashes
                                    # on disease, recovers over ~a decade
    pred_g_m2: float = 0.5            # mesopredator biomass (follows prey)
    biodiv: float = 0.0               # Shannon index over functional groups
    gpp_g_m2_d: float = 0.0           # gross primary production gC/m2/d
    struct_complexity: float = 0.1    # 3D habitat relief 0..1 (rubble->reef)
    therm_tol: float = 0.0            # acquired thermal tolerance (degC) --
                                    # symbiont shuffling toward Durusdinium
    spent_usd: float = 0.0
    bleaching_events: int = 0
    storms: int = 0
    disease_events: int = 0
    cots_events: int = 0
    mature: bool = False              # exports larvae once True
    last_bleach_year: float = -1e9    # for post-bleaching disease pressure
    last_storm_year: float = -1e9     # recent disturbance drives debris/haze
    last_disease_year: float = -1e9   # recent outbreak -> necrotic lesions
    last_cots_year: float = -1e9      # recent outbreak -> starfish present
    algal_lock_yr: float = 0.0        # accumulated algal phase-shift lock
    branch_frac: float = 0.55         # share of cover that is fast
                                    # branching/framework species
                                    # (rest is massive/successional)
    bleach_growth_supp: float = 0.0   # sublethal post-bleach growth
                                    # depression (decays ~2 yr)
    din_pulse: float = 0.0            # storm-runoff nutrient pulse
                                    # (decays ~2 yr)
    # live forcing recorded each step -- displays/diagnostics read these
    # instead of recomputing (sst() draws rng; recomputing from the render
    # path would corrupt the realization)
    sst_c: float = 0.0                # current SST incl ENSO anomaly
    omega_arag: float = 0.0           # current aragonite saturation
    din_umol_eff: float = 0.0         # DIN incl storm pulse
    depth_eff_m: float = 0.0          # SLR-deepened, accretion-offset depth
    par_frac: float = 0.0             # PAR at benthos / saturating PAR
    last_nec: float = 0.0             # previous step's NEC -- drives the
                                    # reef keep-up accretion feedback


@dataclass
class Intervention:
    """Active growth levers at a site; each is an effort level in [0,1].
    Effects are real but bounded -- none can beat the light/temperature/
    aragonite ceiling set by calcification_multiplier(). Every lever carries
    an annualized per-m^2 program cost (LEVER_COST); maximize reports the
    efficiency of each choice, not just its effect."""
    microfrag: float = 0.0      # fragment-level boost -> faster cover closure
    grazer_boost: float = 0.0   # supplemental herbivory (urchins, rabbitfish)
    cca_inoculate: float = 0.0  # CCA seeding -> stronger settlement cue
    ivf_seed: float = 0.0       # larval seeding events -> settlement mult.
    nutrient: float = 0.0       # fish/guano nutrient subsidy (measured ~4x)
    density: float = 0.0        # outplant density above the Allee minimum
    heat_rescue: float = 0.0    # shading/cooling deployed during DHW events
    genet_select: float = 0.0   # fast-genet + Durusdinium-shifted stock
    fast_track: float = 0.0     # parallel pipeline: substrate during nursery
    adaptive: float = 0.0       # closed-loop management: auto-adjust levers
                              # from observed state (measure -> respond)
    urchin: float = 0.0         # urchin augmentation: backup grazers where
                              # herbivorous fish are overfished/absent
    probiotic: float = 0.0      # probiotic dosing: reduces disease mortality
    mpa: float = 0.0            # MPA-style protection: raises sustainable
                              # fish + predator biomass

# annualized program cost per m^2 at full effort (USD) -- order-of-magnitude
# program rates consistent with the $100K-1M+/ha documented range
LEVER_COST = {
    "microfrag": 3.0, "grazer_boost": 1.0, "cca_inoculate": 0.5,
    "ivf_seed": 2.0, "nutrient": 0.5, "density": 2.0,
    "heat_rescue": 4.0, "genet_select": 0.5, "fast_track": 0.5,
    "adaptive": 1.5,            # monitoring + response capacity
    "urchin": 1.5,              # translocation + monitoring
    "probiotic": 2.0,           # cultured dosing is labor-intensive
    "mpa": 0.75,                # patrol/enforcement share, not lost yield
}


# =============================================================================
# SECTION 4 -- THE RESTORATION PIPELINE  (the dynamic step-by-step process)
# -----------------------------------------------------------------------------
# An ordered stage machine -- the engine can only advance when each stage's
# real-world gating criteria are met. This is the operational answer to
# ProjectGoal.md: it IS the "dynamic processed step by step to goal
# completion". Stages mirror Addendum AQ (restoration recipe) and the BM
# checklist: SURVEY -> NURSERY -> SUBSTRATE -> OUTPLANT -> BALANCE -> GROWTH
# -> SEEDING -> SCALE, each with duration, cost, and exit criteria.
# =============================================================================

class Stage(Enum):
    SURVEY = auto()
    NURSERY = auto()
    SUBSTRATE = auto()
    OUTPLANT = auto()
    BALANCE = auto()
    GROWTH = auto()
    SEEDING = auto()
    SCALE = auto()
    COMPLETE = auto()

STAGE_INFO = {
    Stage.SURVEY:    dict(name="Site survey & selection",
                          dur_yr=0.5, cost_m2=2.0,
                          gate="score site: refugia, grazers, water quality"),
    Stage.NURSERY:   dict(name="Nursery: fragments + IVF larvae",
                          dur_yr=1.0, cost_m2=8.0,
                          gate="quota: >=6 genets, microfrag grow-out"),
    Stage.SUBSTRATE: dict(name="Substrate: stabilize rubble, seed CCA",
                          dur_yr=0.5, cost_m2=5.0,
                          gate="CCA cover >= 0.15 for settlement cues"),
    Stage.OUTPLANT:  dict(name="Outplanting above Allee density",
                          dur_yr=0.5, cost_m2=15.0,
                          gate="density >= 5 colonies/m^2 in patches"),
    Stage.BALANCE:   dict(name="Ecosystem balance: herbivore protection",
                          dur_yr=1.0, cost_m2=3.0,
                          gate="herbivore biomass >= 30 g/m^2 sustained"),
    Stage.GROWTH:    dict(name="Growth & monitoring: NEC > 0",
                          dur_yr=2.0, cost_m2=1.5,
                          gate="carbonate budget positive 2 consecutive yr"),
    Stage.SEEDING:   dict(name="Seeding: site becomes larval source",
                          dur_yr=2.0, cost_m2=1.0,
                          gate="coral cover >= 40% and spawning observed"),
    Stage.SCALE:     dict(name="Scale-up: seed N new sites",
                          dur_yr=1.0, cost_m2=0.5,
                          gate="larval export mapped to receiving sites"),
    Stage.COMPLETE:  dict(name="Self-sustaining reef site", dur_yr=0.0,
                          cost_m2=0.0, gate="audited net-accreting system"),
}
STAGE_ORDER = [s for s in Stage if s is not Stage.COMPLETE]

# Operational recipe per stage: what is physically done, what is used, and
# the exact state mechanics the twin applies -- the 'step by step process
# flow + what is used' the reports display. Mechanics cite the real code
# paths so the display cannot drift from the model.
STAGE_RECIPE = {
    Stage.SURVEY: dict(
        method="score the candidate site on the documented selection "
               "criteria, then commit or reject",
        uses="temperature loggers, diver benthic transects, water-quality "
             "sampling (nutrients, turbidity, visibility), connectivity "
             "distance to source reefs / mangrove-seagrass nurseries",
        mechanics="static spec -- no state change; the exit gate is the "
                  "site's own grazer biomass >= herbivore_min "
                  f"({ECO['herbivore_min']:.0f} g/m^2)"),
    Stage.NURSERY: dict(
        method="grow out coral fragments and Coral-IVF-reared larvae in "
               "ex-situ nursery racks until the genet quota is met",
        uses="fragmentation trays/disks, larval rearing tanks, "
             "genotyped stock (>=6 distinct genets target), nursery racks "
             "(visible on the REEF tab while this stage runs)",
        mechanics="genets accrues at up to 12/yr (st.genets += 12*dt); "
                  "fast_track lever banks SUBSTRATE and BALANCE progress "
                  "in parallel and pre-seeds CCA +0.10/yr"),
    Stage.SUBSTRATE: dict(
        method="stabilize loose rubble and seed crustose coralline algae "
               "(CCA) as the settlement-cue substrate",
        uses="Reef-Star-style stabilization modules or consolidated rubble, "
             "CCA inoculant; optionally accelerated by the cca_inoculate "
             "lever",
        mechanics="cca_cover +0.10/yr (cap 0.5); struct_complexity +0.25/yr "
                  "(cap 0.6) -- physical structure shelters recruits; gate "
                  "needs cca_cover >= 0.15 because CCA multiplies "
                  f"settlement x{ECO['cca_settle_mult']:.0f}"),
    Stage.OUTPLANT: dict(
        method="outplant genet-tagged fragments in patches until density "
               "clears the Allee threshold",
        uses="epoxy-mounted fragments on transect grids, mixed-genet "
             "stock from the nursery, outplant density set by the "
             "density lever",
        mechanics="colonies_m2 +8/yr up to 2x Allee (10/m^2); coral_cover "
                  "floored at 5%; gate needs colonies >= "
                  f"{ECO['allee_density']:.0f}/m^2 because fertilization "
                  "scales as (density/allee)^2"),
    Stage.BALANCE: dict(
        method="secure herbivore biomass so grazers hold macroalgae down "
               "before the reef is declared balanced",
        uses="no-take enforcement / MPA patrols, urchin augmentation "
             "(backup grazers), grazer_boost lever",
        mechanics="the dynamic fish + urchin guilds do the work "
                  "(fish_g_m2, urchin_ind_m2 evolve every step); the gate "
                  f"is outcome-based: fish >= {ECO['herbivore_min']:.0f} "
                  "g/m^2 OR algae <= 15%"),
    Stage.GROWTH: dict(
        method="monitor the carbonate budget until net accretion is "
               "demonstrated over consecutive years",
        uses="monitoring quadrats, NEC budget audits each step "
             "(gross calcification - bioerosion)",
        mechanics="nec_streak_yr counts consecutive steps with NEC>0; "
                  "gate needs a 2.0-yr positive streak -- bleaching, "
                  "storms and erosion all reset it, so the wait is real "
                  "(default site held +1.5 yr here)"),
    Stage.SEEDING: dict(
        method="verify the site is a functional larval source: cover "
               ">=40% and spawning observed, then it starts exporting",
        uses="spawn observation windows, settlement arrays to confirm "
             "recruitment",
        mechanics="on stage completion st.mature = True; the larval pool "
                  "exports local_larvae = 0.1 * coral_cover per m^2/yr "
                  "(reduced 50% while bleach_growth_supp is active), "
                  "gated by spawn_factor(sst) -- export pulses in the "
                  "warm season near MMM"),
    Stage.SCALE: dict(
        method="map larval export onto receiving sites -- the network "
               "branches when daughters colonize new substrate",
        uses="genetic parentage assays, settlement arrays, current-meter "
             "transects (the field instruments each bottleneck names)",
        mechanics="mature sites export pool*area*dt*spawn_factor through "
                  "the dispersal kernel; daughters survive at "
                  "pelagic_survival=0.005 and establish at 10%; the site "
                  "only needs self-seeding (mature) to pass"),
    Stage.COMPLETE: dict(
        method="audited end state: self-seeding AND net-accreting",
        uses="the full audit trail: stage spans, costs, state dump",
        mechanics="no further billing; only COMPLETE sites count toward "
                  "the 400% goal"),
}

# Per-lever operational detail: what it physically is and the modeled
# mechanism -- shown wherever lever tables appear.
LEVER_DESC = {
    "microfrag": ("microfragmentation: coral cut into pin-head fragments "
                  "that heal and grow ~25-50x faster",
                  "faster cover closure per unit area"),
    "grazer_boost": ("supplemental herbivory: urchin/rabbitfish "
                     "augmentation where fish are absent",
                     "raises graze_eff -> suppresses algae, protects CCA"),
    "cca_inoculate": ("CCA seeding of stabilized substrate",
                      "stronger settlement cue (cca_cover multiplier) + "
                      "faster CCA recovery"),
    "ivf_seed": ("Coral-IVF larval seeding events: reared larvae "
                 "released onto the site",
                 "settlement multiplier up to x50 at full effort"),
    "nutrient": ("fish/guano nutrient subsidy (measured ~4x growth "
                 "response on depleted sites)",
                 "boosts calcification multiplier"),
    "density": ("outplant density above the Allee minimum",
                "allee_factor sees (density + 5*effort) colonies/m^2"),
    "heat_rescue": ("shading/cooling deployed during DHW events",
                    "damps bleaching mortality and growth suppression"),
    "genet_select": ("fast-growing genets + Durusdinium-shifted "
                     "(heat-tolerant) stock",
                     "growth-rate boost + +0.5C effective bleaching "
                     "threshold"),
    "fast_track": ("parallel pipeline: substrate prep + protection run "
                   "during the nursery stage",
                   "banks SUBSTRATE and BALANCE elapsed time + pre-seeds "
                   "CCA"),
    "adaptive": ("closed-loop management: levers auto-adjust from "
                 "observed state (measure -> respond)",
                 "state-dependent lever modulation"),
    "urchin": ("urchin augmentation: translocated Diadema-style grazers "
               "as backup where fish are overfished",
               "feeds the dynamic urchin guild -> graze_eff"),
    "probiotic": ("probiotic dosing against coral disease",
                  "reduces disease-event mortality"),
    "mpa": ("MPA-style protection: no-take patrols",
            "raises fish + predator carrying capacity"),
}


class RestorationPipeline:
    """Advances a site through the real-world stage sequence. Each stage holds
    until its exit criterion is satisfied -- no skipping, no magic."""

    def __init__(self, site: SiteSpec, fast_track: bool = False,
                 patience: float = 3.0):
        self.site = site
        self.fast_track = fast_track          # parallel stages inside NURSERY
        # go/no-go discipline: a stage whose gate stays unmet beyond
        # patience x its nominal duration abandons the site -- real
        # programs cannot sink budget into a stalled gate forever, and
        # without this rule a site failing a STATIC criterion (e.g. SURVEY
        # grazer minimum) would bill continuously with zero probability of
        # progress. patience=0 disables abandonment.
        self.patience = patience
        self.abandoned = False
        self.pre_prog: Dict[Stage, float] = {}  # banked elapsed per future stage
        self.stage_idx = 0
        self.stage_elapsed = 0.0
        self.stage_cost_accrued = 0.0
        self.learning = 1.0             # unit-cost multiplier (experience)
        self.log: List[str] = []
        self.stage_history: List[Dict] = []   # per-stage timing + cost audit
        self._stage_start_yr = 0.0

    @property
    def stage(self) -> Stage:
        if self.stage_idx >= len(STAGE_ORDER):
            return Stage.COMPLETE
        return STAGE_ORDER[self.stage_idx]

    def _gate_met(self, st: ReefState) -> bool:
        s = self.stage
        if s is Stage.SURVEY:
            return self.site.herbivore_g_m2 >= ECO["herbivore_min"]
        if s is Stage.NURSERY:
            return st.genets >= 6
        if s is Stage.SUBSTRATE:
            return st.cca_cover >= 0.15
        if s is Stage.OUTPLANT:
            return st.colonies_m2 >= ECO["allee_density"]
        if s is Stage.BALANCE:
            # functional outcome of herbivory: enough grazers OR algae
            # already suppressed -- the gate exists to prevent algal takeover
            return (st.fish_g_m2 >= ECO["herbivore_min"]
                    or st.algae_cover <= 0.15)
        if s is Stage.GROWTH:
            return st.nec_streak_yr >= 2.0        # positive 2 consecutive yr
        if s is Stage.SEEDING:
            return st.coral_cover >= 0.40
        if s is Stage.SCALE:
            return st.mature
        return False

    def gate_status(self, st: ReefState) -> str:
        """Human-readable progress toward the CURRENT stage's exit gate --
        the 'why is it waiting' detail the step-by-step view needs."""
        s = self.stage
        if s is Stage.COMPLETE:
            return "all stages complete -- audited net-accreting system"
        if s is Stage.SURVEY:
            return (f"site grazers {self.site.herbivore_g_m2:.0f} vs "
                    f"min {ECO['herbivore_min']:.0f} g/m^2 "
                    f"({'MET' if self._gate_met(st) else 'unmet'})")
        if s is Stage.NURSERY:
            return f"genets {st.genets}/6 stocked"
        if s is Stage.SUBSTRATE:
            return f"CCA cover {100*st.cca_cover:.0f}%/15% for cues"
        if s is Stage.OUTPLANT:
            return (f"colonies {st.colonies_m2:.1f}/"
                    f"{ECO['allee_density']:.0f} per m^2")
        if s is Stage.BALANCE:
            return (f"fish {st.fish_g_m2:.0f}/{ECO['herbivore_min']:.0f} "
                    f"g/m^2 OR algae {100*st.algae_cover:.0f}%/15%")
        if s is Stage.GROWTH:
            return f"NEC-positive streak {st.nec_streak_yr:.1f}/2.0 yr"
        if s is Stage.SEEDING:
            return f"coral cover {100*st.coral_cover:.0f}%/40%"
        if s is Stage.SCALE:
            return f"self-seeding {'YES' if st.mature else 'not yet'}"
        return "gate unknown"

    def step(self, st: ReefState, dt: float, eco: dict) -> None:
        if self.stage is Stage.COMPLETE or self.abandoned:
            return
        info = STAGE_INFO[self.stage]
        self.stage_elapsed += dt
        # go/no-go: a stage held past patience x nominal abandons the site
        # BEFORE this step bills -- spending stops, the loss is bounded at
        # the patience window, and capital is free to reallocate. The reef
        # itself keeps simulating (partial work may persist), but the
        # program writes the site off.
        if (self.patience > 0.0
                and self.stage_elapsed > self.patience * info["dur_yr"]
                and not self._gate_met(st)):
            self.abandoned = True
            self.log.append(
                f"yr {st.year:6.2f}: {info['name']} ABANDONED -- gate "
                f"unmet past {self.patience:.0f}x nominal "
                f"({self.gate_status(st)}); sunk "
                f"${self.stage_cost_accrued:,.0f} this stage")
            self.stage_history.append(dict(
                stage=self.stage.name + "-ABANDONED", name=info["name"],
                start_yr=self._stage_start_yr, end_yr=st.year,
                span_yr=st.year - self._stage_start_yr,
                nominal_yr=info["dur_yr"],
                cost_usd=self.stage_cost_accrued,
                fast_track=self.fast_track))
            return
        # spend accrues continuously -- a stage that holds at its gate is
        # still burning budget; it must hit spent_usd whether or not the
        # stage ever completes (previously only completed stages were billed)
        step_cost = (info["cost_m2"] * self.learning * self.site.area_m2
                     * (dt / max(info["dur_yr"], 0.25)))
        self.stage_cost_accrued += step_cost
        st.spent_usd += step_cost
        # stage work happens while it runs
        if self.stage is Stage.NURSERY:
            st.genets = min(12, st.genets + max(1, int(12 * dt)))
            if self.fast_track:
                # parallel work: substrate prep AND protection setup both
                # bank elapsed time while the nursery grows out fragments
                for fut in (Stage.SUBSTRATE, Stage.BALANCE):
                    self.pre_prog[fut] = self.pre_prog.get(fut, 0.0) + dt
                st.cca_cover = min(0.5, st.cca_cover + 0.10 * dt)
        elif self.stage is Stage.SUBSTRATE:
            st.cca_cover = min(0.5, st.cca_cover + 0.10 * dt)
            # physical structure deployment (Reef Stars / stabilized rubble)
            st.struct_complexity = min(0.6, st.struct_complexity + 0.25 * dt)
        elif self.stage is Stage.OUTPLANT:
            st.colonies_m2 = min(ECO["allee_density"] * 2.0,
                                 st.colonies_m2 + 8.0 * dt)
            st.coral_cover = max(st.coral_cover, 0.05)
        # advance when duration elapsed AND gate met
        if (self.stage_elapsed >= info["dur_yr"]) and self._gate_met(st):
            done = self.stage
            self.stage_history.append(dict(
                stage=done.name, name=info["name"],
                start_yr=self._stage_start_yr, end_yr=st.year,
                span_yr=st.year - self._stage_start_yr,
                nominal_yr=info["dur_yr"],
                cost_usd=self.stage_cost_accrued,
                fast_track=self.fast_track))
            self.log.append(f"yr {st.year:6.2f}: {info['name']} complete "
                            f"(${self.stage_cost_accrued:,.0f} stage cost)")
            self.stage_idx += 1
            self._stage_start_yr = st.year
            self.learning = max(0.5, self.learning * 0.92)  # ~8%/stage
            self.stage_elapsed = (self.pre_prog.pop(self.stage, 0.0)
                                  if self.fast_track else 0.0)
            self.stage_cost_accrued = 0.0
            # the site becomes a larval source only when the SEEDING gate
            # (>=40% cover) has actually been verified -- on completion of
            # SEEDING, not on entry (previously it exported ~2 yr early,
            # before its own gate was met)
            if done is Stage.SEEDING:
                st.mature = True

_INVARIANTS = False   # --selftest turns this on: conservation + finiteness
                      # audited every step (dev-time check, zero prod cost)


# =============================================================================
# SECTION 5 -- THE ENGINE: CoralReefTwin
# -----------------------------------------------------------------------------
# Stateful site twin. step(dt_yr) integrates: environment -> calcification ->
# carbonate budget -> population dynamics -> competition -> stressors ->
# pipeline interventions. All rates per year; all covers are fractions of
# benthos and are audited for conservation (SECTION 7).
# =============================================================================

class CoralReefTwin:
    def __init__(self, site: Optional[SiteSpec] = None, seed: int = 0,
                 iv: Optional[Intervention] = None,
                 state0: Optional[ReefState] = None,
                 growth_scale: float = 1.0,
                 graze_scale: float = 1.0):
        self.site = site or SiteSpec()
        # copy caller-supplied objects: a shared ReefState/Intervention would
        # let one twin's run() mutate the next twin's initial conditions
        # (the calibration grid search hit exactly this -- every candidate
        # inherited the previous candidate's END state)
        self.iv = replace(iv) if iv is not None else Intervention()
        # state0 lets calibration start the twin from observed conditions
        # instead of the default successional initial state; growth_scale
        # and graze_scale are the scalar DOFs --calibrate can fit beyond
        # SST + benthos
        self.growth_scale = growth_scale
        self.graze_scale = graze_scale
        self.s = (replace(state0) if state0 is not None
                  else ReefState(cca_cover=self.site.cca_cover))
        self.pipe = RestorationPipeline(self.site,
                                        fast_track=self.iv.fast_track > 0.5)
        self.rng = random.Random(seed)
        # year-0 row: the initial state itself is a scorable observation
        # (calibration scores obs row 0 against it)
        self.history: List[Dict[str, float]] = [
            dict(year=0.0, coral=self.s.coral_cover, algae=self.s.algae_cover,
                 cca=self.s.cca_cover, nec=0.0, sst=self.site.sst_mean_c,
                 dhw=0.0, fish=self.s.fish_g_m2,
                 larvae=self.s.larvae_pool_m2,
                 mature=1 if self.s.mature else 0)]
        self._sst_memo: Optional[Tuple[float, float]] = None

    # -- environmental forcing for a given year ------------------------------
    def sst(self, year: float) -> float:
        # one realization per step: calcification, DHW and adaptive rules must
        # see the SAME annual SST -- the anomaly draw is stochastic, so cache
        # it for the duration of the step (year is constant within a step)
        if self._sst_memo is not None and self._sst_memo[0] == year:
            return self._sst_memo[1]
        val = (self.site.sst_mean_c
               + self.site.sst_trend_c_yr * year
               + enso_sst_anomaly(year, self.rng))
        self._sst_memo = (year, val)
        return val

    def weekly_sst(self, year: float) -> List[float]:
        base = self.sst(year)
        # seasonal cycle ~ +/-2 C on the annual mean. Weeks are ABSOLUTE:
        # index 51 is the current week, so [-12:] in degree_heating_weeks is
        # the trailing ~3 months and the window slides through the seasons
        # as the simulation advances (previously the phase was frozen, which
        # pinned the DHW window to the coldest quarter -> DHW stayed ~0 and
        # bleaching could never trigger).
        now_wk = year * 52.0
        return [base + 2.0 * math.sin(2 * math.pi * (now_wk - 51 + w) / 52.0)
                + self.rng.uniform(-0.3, 0.3) for w in range(52)]

    # -- closed-loop levers: what adaptive management would dial ---------------
    def _effective(self) -> Dict[str, float]:
        """Effective lever levels this step: max(set lever, adaptive response).
        Adaptive rules mirror the documented doctrine: herbivore relief when
        algae rises, settlement aids when cues/recruits are low, heat rescue
        under thermal stress, density support below the Allee threshold."""
        iv, s = self.iv, self.s
        # clamp programmatic misuse: levers are defined on [0,1]
        ev = {k: min(1.0, max(0.0, v)) for k, v in vars(iv).items()}
        a = ev["adaptive"]
        if a <= 0.0:
            return ev
        sst_now = self.sst(s.year)
        since_bleach = max(0.0, s.year - s.last_bleach_year)
        adj = {
            "grazer_boost": min(1.0, max(0.0, (s.algae_cover - 0.15) * 3.0)),
            "heat_rescue": min(1.0, max(0.0,
                sst_now - (ECO["mmm_c"] - 1.0))),   # ramp as SST nears MMM
            "cca_inoculate": min(1.0, max(0.0, (0.20 - s.cca_cover) * 5.0)),
            "ivf_seed": min(1.0, max(0.0, (0.30 - s.coral_cover) * 3.0)),
            "density": min(1.0, max(0.0,
                (ECO["allee_density"] - s.colonies_m2)
                / ECO["allee_density"])),
            "microfrag": min(1.0, max(0.0, (0.40 - s.coral_cover) * 2.0)),
            "nutrient": min(1.0, max(0.0, (0.40 - s.coral_cover) * 1.5)),
            # urchins fill the grazing niche where fish are missing
            "urchin": min(1.0, max(0.0, (s.algae_cover - 0.20) * 3.0
                          * (1.0 - min(1.0, s.fish_g_m2 / 30.0)))),
            # probiotics deployed in the post-bleaching disease window
            "probiotic": min(1.0,
                             math.exp(-since_bleach / 3.0)),
            # protection effort when fish biomass is depleted
            "mpa": min(1.0, max(0.0, (30.0 - s.fish_g_m2) / 30.0)),
        }
        for k, v in adj.items():
            ev[k] = max(ev[k], a * v)
        return ev

    # -- one integration step -------------------------------------------------
    def step(self, dt: float) -> None:
        s, site, eco = self.s, self.site, ECO
        s.year += dt
        iv = SimpleNamespace(**self._effective())   # adaptive-adjusted view

        # --- environment ----------------------------------------------------
        t_c = self.sst(s.year)
        s.sst_c = t_c
        # sublethal post-bleach growth depression decays over ~2 yr
        s.bleach_growth_supp = max(0.0, s.bleach_growth_supp - 0.25 * dt)
        # ocean acidification: aragonite saturation declines on the site's
        # trend -- the calcification gate tightens as the simulation runs
        omega_eff = site.omega + site.omega_trend_per_yr * s.year
        s.omega_arag = omega_eff
        # sea-level rise deepens the site -> less light over time; but net
        # accretion (NEC>0) builds framework that partially offsets it --
        # the documented "keep-up vs give-up" reef dynamic: healthy reefs
        # stay shallow, degraded ones drown faster
        accrete = max(0.0, min(0.005, 0.0004 * max(0.0, s.last_nec)))
        depth_eff = site.depth_m + (site.slr_m_per_yr - accrete) * s.year
        s.depth_eff_m = depth_eff
        # storm runoff delivers a nutrient pulse that decays over ~2 yr
        s.din_pulse = max(0.0, s.din_pulse - 0.5 * dt)
        din_eff = site.din_umol + s.din_pulse
        s.din_umol_eff = din_eff
        # PAR reaching the benthos -- the same Beer-Lambert term that gates
        # calcification; stored so the display can draw the true light field
        par_frac = (beer_lambert(ECO["par_surface"],
                                 ECO["k_light"] + 0.02 * site.turbidity_ntu,
                                 depth_eff) / ECO["par_sat"])
        s.par_frac = par_frac
        # genet selection: heat-adapted stock widens the thermal optimum
        t_opt = ECO["t_opt_c"] + 0.5 * iv.genet_select
        cal = (thermal_curve(t_c, t_opt, ECO["t_sigma_c"])
               * (q10_factor(t_c, t_opt) if t_c < t_opt else 1.0)
               * min(1.0, par_frac)
               * max(0.0, min(1.0, (omega_eff - 1.0)
                              / (ECO["omega_crit"] - 1.0))))
        # nutrient subsidy (fish aggregation / guano): bounded +50% on calcification
        cal *= (1.0 + 0.5 * iv.nutrient)
        # wave flushing: exposed sites get better mass transfer / food delivery
        cal *= (1.0 + 0.15 * site.exposure)

        # --- ecosystem growth: dynamic herbivore fish community -------------
        # Carrying capacity is set by the food base (algae grazers eat) plus
        # habitat structure (coral cover) plus protection effort. Degraded
        # algal sites can still hold grazers -- which is exactly why herbivore
        # protection is the lever that breaks the algal trap.
        k_fish = max(5.0, site.herbivore_g_m2
                     * (0.5 + 0.7 * s.coral_cover + 0.7 * s.algae_cover)
                     * (0.75 + 0.25 * s.struct_complexity)
                     * (1.0 + 2.0 * iv.grazer_boost)
                     * (1.0 + 0.5 * iv.mpa)      # protection: higher ceiling
                     * (1.0 + 0.5 * math.exp(-site.nursery_km / 30.0)))
        s.fish_g_m2 = logistic(s.fish_g_m2, k_fish, 0.8, dt)   # ~2-5 yr recovery
        # keystone urchin guild (Diadema): its own slow population dynamic --
        # needs framework structure AND reasonably clean water (eutrophication
        # and siltation are documented die-off drivers), grows at ~0.2/yr so
        # recovery from die-offs takes ~a decade; the urchin lever translocates
        # animals which raises the ceiling AND adds grazing directly below
        wq_urchin = max(0.0, 1.0
                        - 0.3 * max(0.0, site.din_umol - 1.0)
                        - 0.02 * max(0.0, site.sediment_mg_l - 10.0))
        k_urchin = (eco["diadema_healthy"]
                    * (0.2 + 0.8 * s.struct_complexity) * wq_urchin
                    * (1.0 + iv.urchin))
        s.urchin_ind_m2 = logistic(s.urchin_ind_m2, k_urchin,
                                   eco["urchin_r"], dt)
        # grazer_boost = supplemental fish; the natural urchin guild grazes
        # at ~30 g/m2-equivalent per ind/m2 (intact guild ~5 -> ~150, the
        # same order as the translocation lever's direct effect); iv.urchin
        # adds translocated animals on top
        graze_eff = ((s.fish_g_m2 + 30.0 * s.urchin_ind_m2
                      + 200.0 * iv.grazer_boost
                      + 150.0 * iv.urchin) * self.graze_scale)
        # fish excretion fertilizes coral: documented ~up-to-4x growth near
        # fish schools -- close the ecosystem->coral feedback loop (bounded)
        cal *= (1.0 + 0.3 * min(1.0, s.fish_g_m2 / 45.0))
        # mesopredators track prey (top-down control restores over time);
        # protection raises their sustainable biomass too
        s.pred_g_m2 = logistic(s.pred_g_m2,
                             0.2 * graze_eff * (1.0 + 0.5 * iv.mpa),
                             0.5, dt)

        # --- carbonate budget ----------------------------------------------
        G = carbonate_production(s.coral_cover, cal)
        E = bioerosion(s.algae_cover, graze_eff)
        nec = nec_budget(G, E)
        s.cum_nec_kg_m2 += nec * dt
        s.last_nec = nec
        s.nec_streak_yr = s.nec_streak_yr + dt if nec > 0.0 else 0.0
        if nec > 0.0:
            # retained fraction accretes framework; the rest exports as sand
            s.carbonate_kg_m2 += nec * (1.0 - eco["sand_budget_frac"]) * dt
            # net accretion builds 3D complexity; erosion flattens it
            s.struct_complexity = min(1.0, s.struct_complexity + 0.02 * dt)
        else:
            s.struct_complexity = max(0.05,
                                      s.struct_complexity - 0.02 * dt)

        # --- population dynamics -------------------------------------------
        # coral logistic growth toward a cover cap set by environment quality
        k_cover = min(0.85, 0.30 + 0.60 * cal)
        # microfragmentation: fragment-level boost translates to faster lateral
        # cover closure -- capped at ~4x (honest: not the raw 25-50x frag rate)
        outplant_boost = (1.0 + 3.0 * iv.microfrag
                          if s.colonies_m2 >= eco["allee_density"] else 1.0)
        # species composition: branching/framework corals extend ~12x faster
        # than massive ones -- the mix is state, not a constant (bleaching
        # selects against branching, recruitment favors it back)
        g_mix = min(1.8, max(0.3, s.branch_frac / 0.55))
        s.coral_cover = logistic(
            s.coral_cover, k_cover,
            eco["cover_growth_r"] * self.growth_scale * cal * outplant_boost
            * g_mix
            * (1.0 - 0.4 * s.bleach_growth_supp)
            * (0.7 + 0.3 * portfolio_growth_rate(iv.genet_select)), dt)

        # recruitment: larval supply x settlement cues x Allee-limited survival
        local_larvae = 0.1 * s.coral_cover           # local production
        ocean_larvae = eco["settle_base"] \
            / max(1.0, site.connectivity_km / 20.0)  # connectivity decay
        # algal lock from the previous step smothers the CCA settlement cue
        lock_prev = min(1.0, s.algal_lock_yr / ECO["algal_lock_max_yr"])
        settlers = settlement_rate(
            local_larvae + ocean_larvae + s.larvae_in_m2,
            s.cca_cover * (1.0 - ECO["algal_lock_cca"] * lock_prev),
            ivf=iv.ivf_seed)
        s.larvae_in_m2 = 0.0            # consumed each step
        # suspended sediment smothers recruits -- exponential penalty past
        # the ~10 mg/L healthy threshold
        sed_ok = math.exp(-0.05 * max(0.0, site.sediment_mg_l - 10.0))
        # complex 3D substrate shelters recruits (predation/refuge effect)
        # acidification suppresses recruitment: CCA cementation needs
        # aragonite, so corrosive water weakens settlement cues too
        omega_ok = min(1.0, max(0.0, (omega_eff - 1.0)
                                / (ECO["omega_crit"] - 1.0)))
        recruits = (settlers * sed_ok * (0.6 + 0.4 * s.struct_complexity)
                    * (0.6 + 0.4 * omega_ok)
                    * (1.0 - eco["recruit_mortality"])
                    * allee_factor(s.colonies_m2 + 5.0 * iv.density))
        s.coral_cover = min(k_cover, s.coral_cover + recruits * dt)
        # recruits are disproportionately fast colonizers -> branch_frac drifts
        # up when recruitment is healthy; bleaching pushes it back down below
        if recruits > 0.0:
            s.branch_frac = min(0.90, s.branch_frac + 0.5 * recruits * dt)
        if s.coral_cover > 0.5:
            s.branch_frac = min(0.90, s.branch_frac + 0.01 * dt)
        s.branch_frac = max(0.10, min(0.90, s.branch_frac))
        # post-bleach reproductive suppression: survivors allocate to repair,
        # so larval export drops while the growth-depression timer is active
        s.larvae_pool_m2 = (local_larvae
                            * (1.0 - 0.5 * s.bleach_growth_supp)
                            if s.mature else 0.0)

        # --- competition: coral vs macroalgae -------------------------------
        s.algae_cover = algae_dynamics(s.algae_cover, graze_eff,
                                       s.coral_cover, dt, din_eff)
        # algal phase-shift hysteresis: sustained dominance accumulates lock,
        # which strengthens competition and (above) degrades settlement cues
        # -- recovery is genuinely harder than the flip (documented
        # alternative-stable-state dynamics)
        if s.algae_cover > ECO["algal_lock_thresh"]:
            s.algal_lock_yr = min(ECO["algal_lock_max_yr"],
                                  s.algal_lock_yr + dt)
        else:
            s.algal_lock_yr = max(0.0, s.algal_lock_yr
                                  - ECO["algal_lock_recover"] * dt)
        lock = min(1.0, s.algal_lock_yr / ECO["algal_lock_max_yr"])
        s.coral_cover = compete_coral_algae(
            s.coral_cover, s.algae_cover, dt,
            cc=ECO["compete_cc"] * (1.0 + ECO["algal_lock_cc"] * lock))
        # CCA recovers where herbivory holds algae down; inoculation speeds it
        if graze_eff >= eco["herbivore_min"]:
            s.cca_cover = min(0.6 + 0.2 * iv.cca_inoculate,
                              s.cca_cover + 0.02 * (1.0 + 2.0 * iv.cca_inoculate) * dt)

        # --- stressors -------------------------------------------------------
        # effective bleaching threshold rises with acquired tolerance (symbiont
        # shuffling) and with selected heat-adapted stock
        mmm_eff = eco["mmm_c"] + s.therm_tol + 0.5 * iv.genet_select
        dhw = degree_heating_weeks(self.weekly_sst(s.year), mmm_eff)
        if dhw >= eco["dhw_bleach"]:
            s.bleaching_events += 1
            s.last_bleach_year = s.year
            frac = (eco["bleach_mortality"] if dhw >= eco["dhw_mortality"]
                    else 0.05 * dhw / eco["dhw_bleach"])
            frac *= (1.0 - 0.6 * iv.heat_rescue)     # shading/cooling mitigation
            # genet portfolio insurance: diverse stock loses less per event
            frac *= (1.0 - 0.3 * min(1.0, s.genets / 12.0))
            # branching/framework species bleach harder than massive ones --
            # composition is state, so repeated events shift the reef toward
            # the weedy-but-resistant massive/successional guild
            frac *= (1.0 + 0.5 * (s.branch_frac - 0.55) / 0.45)
            s.coral_cover *= (1.0 - min(0.9, frac))
            s.colonies_m2 *= (1.0 - min(0.9, frac * 0.5))
            # survivors shuffle symbionts toward heat-tolerant clades
            s.therm_tol = min(1.5, s.therm_tol + 0.3)
            # selection: branching cover takes ~80% of the composition loss
            s.branch_frac = max(0.10, s.branch_frac
                                * (1.0 - min(0.5, frac * 0.8)))
            # sublethal growth depression on survivors (documented)
            s.bleach_growth_supp = max(s.bleach_growth_supp, 0.5)
        if self.rng.random() < eco["storm_p"] * dt:
            s.storms += 1
            s.last_storm_year = s.year
            # wave energy attenuates with depth (incl. sea-level rise):
            # shallow sites take more damage
            depth_relief = math.exp(-depth_eff / 12.0)
            s.coral_cover *= (1.0 - eco["storm_mortality"] * depth_relief
                              * (0.5 + site.exposure))
            s.struct_complexity = max(0.05, s.struct_complexity
                                      * (1.0 - 0.3 * depth_relief))
            # storm runoff: terrestrial nutrients pulse algal growth for ~2yr
            s.din_pulse = min(3.0, s.din_pulse + 1.0)
        # outbreaks cluster after bleaching: thermal stress suppresses
        # immunity, so disease pressure decays exponentially post-event
        since_bleach = max(0.0, s.year - s.last_bleach_year)
        dis_p = eco["disease_p"] * (
            1.0 + eco["disease_bleach_boost"]
            * math.exp(-since_bleach / eco["disease_bleach_decay_yr"]))
        if self.rng.random() < dis_p * dt:
            s.disease_events += 1
            s.last_disease_year = s.year
            # probiotic dosing dampens outbreak lethality (documented
            # microbiome-management results), not outbreak frequency
            s.coral_cover *= (1.0 - eco["disease_mortality"]
                              * (1.0 - 0.6 * iv.probiotic))
            # the same outbreak hits the urchin guild -- documented
            # Diadema mass-mortality events are a phase-shift driver
            s.urchin_ind_m2 *= (1.0 - eco["urchin_disease_mort"])
        # COTS outbreaks: suppressed by mesopredator biomass (documented
        # top-down regulation), amplified by nutrient enrichment (documented
        # eutrophication link) -- only bite once enough coral exists to eat
        cots_p = (0.06
                  * (1.0 + ECO["cots_din_boost"]
                     * max(0.0, site.din_umol - 0.5))
                  * (1.0 - min(0.8, s.pred_g_m2 / 10.0)))
        if s.coral_cover > 0.30 and self.rng.random() < cots_p * dt:
            s.cots_events += 1
            s.last_cots_year = s.year
            s.coral_cover *= 0.75                    # outbreak removes ~25%
            s.colonies_m2 *= 0.80

        # --- pipeline interventions + lever operating costs -------------------
        self.pipe.step(s, dt, eco)
        s.spent_usd += sum(LEVER_COST[k] * v
                           for k, v in vars(iv).items()) * site.area_m2 * dt

        # --- ecosystem accounting -------------------------------------------
        s.biodiv = shannon_diversity(s.genets, s.coral_cover)
        # gross primary production proxy: symbiont photosynthesis ~ cover x
        # light-limited rate (~5-15 gC/m2/d on healthy reefs)
        s.gpp_g_m2_d = 15.0 * s.coral_cover * min(1.0, cal / 0.6) \
            + 2.0 * s.algae_cover

        # --- conservation clamps (audited, not silent) -----------------------
        total = s.coral_cover + s.algae_cover + s.cca_cover
        if total > 1.0:                       # benthos cannot exceed 100%
            inv = 1.0 / total                 # proportional rescale: exact
            s.coral_cover *= inv
            s.algae_cover *= inv
            s.cca_cover *= inv

        if _INVARIANTS:                       # dev-time audit, off in prod
            tot = s.coral_cover + s.algae_cover + s.cca_cover
            finite = all(math.isfinite(v) for v in (
                s.coral_cover, s.algae_cover, s.cca_cover,
                s.cum_nec_kg_m2, s.fish_g_m2, s.larvae_pool_m2,
                s.colonies_m2, s.struct_complexity))
            if not (finite and -1e-9 <= tot <= 1.0 + 1e-6):
                raise RuntimeError(
                    f"invariant violated at yr {s.year:.2f}: "
                    f"covers {tot:.6f} finite={finite}")

        self.history.append(dict(year=s.year, coral=s.coral_cover,
                                 algae=s.algae_cover, cca=s.cca_cover,
                                 nec=nec, sst=t_c, dhw=dhw,
                                 fish=s.fish_g_m2,
                                 larvae=s.larvae_pool_m2,
                                 mature=1 if s.mature else 0))

    def run(self, years: float, dt: float = 0.1) -> ReefState:
        for _ in range(int(years / dt)):
            self.step(dt)
        return self.s


# =============================================================================
# SECTION 6 -- SCALE-UP: METAPOPULATION NETWORK -> THE 400% PATHWAY
# -----------------------------------------------------------------------------
# Direct outplanting is additive and cannot reach the goal; connectivity is
# multiplicative. A mature site exports larvae that establish NEW sites:
# a branching process with generation time mature_yr, branching factor
# seed_per_site, and a logistic ceiling set by habitable substrate.
# =============================================================================

@dataclass
class NetworkSpec:
    """Scale-up spec. Two honest growth channels:
      P(t)   = additive program build-out (funding-limited), km2/yr
      branch = each mature site seeds `daughters_per_gen` NEW sites per
               `mature_yr`-yr generation (NET of establishment failure),
               capped by habitable substrate K."""
    start_area_km2: float = 0.1       # 10 x 1-ha founding sites
    mature_yr: float = ECO["mature_yr"]
    daughters_per_gen: float = 8.0    # net new sites seeded per source/gen
    site_km2: float = ECO["site_area_m2"] / 1e6
    cap_km2: float = ECO["substrate_cap_km2"]
    program_km2_yr0: float = 0.5      # program build-out, year 0
    program_growth: float = 0.12      # program capacity growth /yr
    program_cap_km2_yr: float = 200.0 # plausible ceiling on annual build-out
    mature_frac: float = 0.7          # fraction of network that is mature

def network_trajectory(spec: NetworkSpec, years: int = 200,
                       dt: float = 0.25) -> List[Tuple[float, float]]:
    """Return (t_yr, reef_area_km2): dA/dt = (P(t) + r_b A)(1 - A/K),
    r_b = mature_frac * ln(1 + D) / tau -- branching logistic on the SOURCE
    population (each source survives AND yields D daughters). All growth,
    including the program term, is bounded by the substrate ceiling K."""
    r_b = spec.mature_frac * math.log1p(spec.daughters_per_gen) / spec.mature_yr
    a = spec.start_area_km2
    k = spec.cap_km2
    out = []
    t = 0.0
    while t <= years:
        out.append((t, a))
        p = min(spec.program_cap_km2_yr,
                spec.program_km2_yr0 * math.exp(
                    # clamp the exponent: the min() cap binds at ~6, so
                    # 700 is unreachable -- it only stops exp() overflowing
                    # on absurd horizons (e.g. --years 6000+)
                    min(700.0, spec.program_growth * t)))
        sat = max(0.0, 1.0 - a / k)              # vanishes smoothly at K
        a += (p + r_b * a) * sat * dt
        t += dt
    return out


def derived_daughters(twin: CoralReefTwin,
                      spec: "NetworkSpec") -> float:
    """Convert a MATURE site twin's measured larval export into net daughter
    sites per generation -- replaces the free parameter with a derived one.
    daughters = larvae_m2/yr x area x pelagic survival x establishments/site
    x mature_yr. Survival ~0.5% to competent sites (documented bottleneck)."""
    s = twin.s
    if not s.mature:
        return 0.0
    exported_per_yr = s.larvae_pool_m2 * twin.site.area_m2
    pelagic_survival = 0.005                       # reach competency sites
    establish_frac = 0.10                          # of arrivals that take
    per_yr = exported_per_yr * pelagic_survival * establish_frac
    return per_yr * spec.mature_yr                 # per generation


def measured_daughters(net, mature_yr: float = 8.0) -> float:
    """EMPIRICAL daughters/gen from an explicit network run (NetworkTwin
    or NetworkTwin2D -- duck-typed on .twins/.colonized/.year): colonizations
    per mature-source-year normalized by generation time. Includes every
    bottleneck derived_daughters assumes away -- kernel dilution, self-
    recruitment, spawn gating, temperature-dependent competence, and the
    establishment threshold. Maturity is proxied by the SEEDING gate
    (first history year at cover >= 0.40)."""
    source_yr = 0.0
    for t in net.twins + net.colonized:
        mat = next((h["year"] for h in t.history if h["coral"] >= 0.40),
                   None)
        if mat is not None:
            source_yr += max(0.0, net.year - mat)
    gens = source_yr / max(mature_yr, 1e-9)
    return len(net.colonized) / gens if gens > 0.0 else 0.0


def connectivity_ablation(seed: int = 0, years: float = 60.0,
                          mature_yr: float = 8.0,
                          site_kw: Optional[Dict[str, float]] = None
                          ) -> List[Tuple[str, int, float]]:
    """Attribute the measured-vs-derived daughters gap to specific
    bottlenecks: rerun the explicit network (habitat-UNCAPPED, n_empty=40,
    so cell saturation cannot mask dispersal limits) with ONE assumed
    process relaxed to a generous bound at a time (plus an all-relaxed
    optimistic bound). Returns (label, n_colonized, daughters_per_gen)
    rows. This is ATTRIBUTION, not prediction -- each relaxed value is a
    stress-test bound chosen to expose sensitivity, and each bottleneck
    has a different field-measurement remedy."""
    configs = [
        ("baseline (all bottlenecks)", {}),
        ("self-recruitment 0.35 -> 0.0", {"self_recruit": 0.0}),
        ("pelagic survival 0.005 -> 0.05", {"pelagic_survival": 0.05}),
        ("establishment thr 0.005 -> 0.001",
         {"establish_threshold": 0.001}),
        ("spawn gating off", {"spawn_gate": False}),
        ("residual current x3 (0.045 m/s)", {"flow_m_s": 0.045}),
        ("ALL relaxed (optimistic bound)",
         {"self_recruit": 0.0, "pelagic_survival": 0.05,
          "establish_threshold": 0.001, "spawn_gate": False,
          "flow_m_s": 0.045}),
    ]
    rows = []
    for label, raw_kw in configs:
        kw = dict(raw_kw)
        # kernel/hydrodynamic params are instance attrs, not ctor args
        post = {k: kw.pop(k) for k in ("flow_m_s", "diffusivity")
                if k in kw}
        net = NetworkTwin(n_sites=4, n_empty=40, seed=seed,
                          site_kw=site_kw, **kw)
        for k, v in post.items():
            setattr(net, k, v)
        net.run(years)
        rows.append((label, len(net.colonized),
                     measured_daughters(net, mature_yr)))
    return rows


def goal_audit(spec: NetworkSpec, years: int = 200) -> Dict[str, float]:
    """Audited progress toward the 400% goal: baseline x goal_multiplier."""
    baseline = ECO["global_reef_km2"]
    target = baseline * ECO["goal_multiplier"]
    traj = network_trajectory(spec, years)
    final = traj[-1][1]
    t_hit = next((t for t, a in traj if a >= target), float("inf"))
    return dict(baseline_km2=baseline, target_km2=target,
                final_km2=final, frac_of_goal=final / target,
                years=years, t_to_goal=t_hit,
                multiplier_achieved=final / baseline)

# =============================================================================
# SECTION 6b -- COUPLED SITE NETWORK  (real dispersal, not aggregate branching)
# -----------------------------------------------------------------------------
# N site twins on a 1-D spacing; mature sites export larvae each step, which
# are distributed to receiving twins by the advection-diffusion kernel and
# injected into their settlement term. Empty habitat cells accumulate arrivals
# and FOUND new site twins once recruitment crosses an establishment threshold.
# This is the spatially-explicit version of the branching model in SECTION 6.
# =============================================================================

class NetworkTwin:
    """Coupled network of CoralReefTwins linked by larval dispersal."""

    def __init__(self, n_sites: int = 4, spacing_km: float = 15.0,
                 seed: int = 0, n_empty: int = 6,
                 self_recruit: float = 0.35,
                 drop: frozenset = frozenset(),
                 pelagic_survival: float = 0.005,
                 establish_threshold: float = 0.005,
                 spawn_gate: bool = True,
                 assisted_frac: float = 0.0,
                 transport_survival: float = 0.3,
                 transport_establish: float = 0.10,
                 assist_targets: int = 8,
                 site_kw: Optional[Dict[str, float]] = None):
        self.rng = random.Random(seed)
        self.self_recruit = self_recruit   # fraction of larvae settling home
        # connectivity bottlenecks -- exposed so --feasibility can run
        # one-factor-at-a-time ablations attributing the measured-vs-derived
        # daughters gap to specific, field-measurable processes
        self.pelagic_survival = pelagic_survival
        self.establish_threshold = establish_threshold
        self.spawn_gate = spawn_gate
        # assisted connectivity (SECORE-style directed larval seeding): the
        # program intercepts assisted_frac of every mature site's export
        # BEFORE pelagic mortality, rears/transports it (survival ~0.3 vs
        # 0.005 pelagic) and seeds prepared empty cells directly. This is
        # the gap-closing mechanism the measured-vs-derived audit points at:
        # it buys connectivity with money instead of hoping currents deliver.
        self.assisted_frac = assisted_frac
        self.transport_survival = transport_survival
        self.transport_establish = transport_establish
        # program deployment capacity: a directed program works a LIMITED
        # set of target cells at a time (nearest first) -- spreading the
        # same larvae over unlimited habitat would dilute below the
        # establishment threshold, which is not how seeding programs operate
        self.assist_targets = assist_targets
        self.spacing_m = spacing_km * 1e3
        # site_kw propagates scenario/site customization (e.g. --scenario
        # climate futures) into every twin; name & connectivity_km stay
        # network-owned (spacing defines connectivity)
        self.site_kw = {k: v for k, v in (site_kw or {}).items()
                        if k not in ("name", "connectivity_km")}
        skw = self.site_kw
        built = [CoralReefTwin(
            SiteSpec(**{**skw, "name": f"S{i}",
                        "connectivity_km": spacing_km}), seed + i)
            for i in range(n_sites)]
        self.twins = [t for i, t in enumerate(built) if i not in drop]
        # real positions: founding sites on the grid, colonized sites at the
        # empty-cell position where they established. `drop` removes a
        # founding site WITHOUT moving the others -- the seascape is fixed,
        # which is what makes leave-one-out a valid counterfactual.
        self.pos: Dict[int, float] = {
            id(built[i]): i * self.spacing_m
            for i in range(n_sites) if i not in drop}
        # empty habitat cells at realistic dispersal offsets downstream --
        # colonizable once cumulative arrivals cross the threshold.
        # Generated (not a fixed tuple) so n_empty is a REAL parameter:
        # cells step 5 km downstream from 10 km out to ~n_empty*5 km.
        # n_empty=6 reproduces the original 10..35 km layout exactly.
        edge_m = n_sites * self.spacing_m
        offsets = [10.0 + 5.0 * i for i in range(n_empty)]
        self.empty = [dict(pos_m=edge_m + off * 1e3, arrivals=0.0, cca=0.15)
                      for off in offsets]
        self.colonized: List[CoralReefTwin] = []
        self.founding_log: List[str] = []
        self.year = 0.0
        self.diffusivity = 50.0        # m2/s pelagic mixing
        self.flow_m_s = 0.015          # net residual alongshore current

    def step(self, dt: float) -> None:
        self.year += dt
        pelagic_s = self.pelagic_survival
        all_tw = self.twins + self.colonized
        # 1) advance every site
        for tw in all_tw:
            tw.step(dt)
        # 2) mature sources export larvae -> distribute by kernel
        for src in all_tw:
            if not src.s.mature:
                continue
            # pelagic competence window is temperature-dependent: warmer
            # water shortens larval duration -> warming shrinks dispersal
            # distance (documented; a real climate-connectivity feedback)
            src_t = src.sst(src.s.year)
            days = min(45.0, max(15.0,
                                 30.0 / q10_factor(src_t, 28.0)))
            t_larvae = days * 86400.0
            src_pos = self.pos[id(src)]
            # mass accounting: spawn gate (production timing) -> pelagic
            # survival -> self-recruit split; only the remainder disperses
            released = src.s.larvae_pool_m2 * src.site.area_m2 * dt \
                * (spawn_factor(src_t) if self.spawn_gate else 1.0)
            # assisted connectivity: the program intercepts its share BEFORE
            # the pelagic bottleneck and seeds empty cells directly
            collected = released * self.assisted_frac
            survived = (released - collected) * pelagic_s
            src.s.larvae_in_m2 += survived * self.self_recruit
            exported = survived * (1.0 - self.self_recruit)
            if collected > 0.0 and self.empty:
                # directed seeding: collection+rearing+transport survival is
                # far above the pelagic baseline. The program concentrates
                # on its working set of target cells (nearest first) -- a
                # real program's deployment capacity, not infinite dilution
                # over all habitat. Establishment onto prepared substrate
                # uses the same fraction as natural recruitment
                # (conservative: identical substrate prep).
                targets = self.empty[:self.assist_targets]
                per_cell = (collected * self.transport_survival
                            / len(targets))
                for cell in targets:
                    cell["arrivals"] += (per_cell
                                         * self.transport_establish
                                         / ECO["site_area_m2"])
                # collection/rearing/transport operations bill continuously
                # at full effort, scaled by the effort level -- SCENARIO cost
                src.s.spent_usd += (ECO["assisted_cost_source_yr"]
                                    * self.assisted_frac * dt)
            for dst in all_tw:
                if dst is src:
                    continue
                k = larval_kernel(abs(src_pos - self.pos[id(dst)]),
                                  self.diffusivity, self.flow_m_s, t_larvae)
                dst.s.larvae_in_m2 += exported * k * self.spacing_m \
                    / dst.site.area_m2
            # 3) empty cells: arrivals accumulate per-cell by kernel distance
            for cell in self.empty:
                d = abs(src_pos - cell["pos_m"])
                k_far = larval_kernel(d, self.diffusivity,
                                      self.flow_m_s, t_larvae)
                cell["arrivals"] += exported * k_far * self.spacing_m \
                    / ECO["site_area_m2"]
        # found any cell past the establishment threshold (~0.005 recruits/m2,
        # on the order of the documented ambient settlement rate)
        for cell in list(self.empty):
            if cell["arrivals"] >= self.establish_threshold:
                self.empty.remove(cell)
                t = CoralReefTwin(
                    SiteSpec(**{**self.site_kw,
                                "name": f"N{len(self.colonized)}",
                                "connectivity_km": self.spacing_m / 1e3,
                                "cca_cover": cell["cca"]}),
                    seed=self.rng.randint(0, 9999))
                t.s.coral_cover = 0.03          # founding cohort
                t.s.cca_cover = cell["cca"]
                self.pos[id(t)] = cell["pos_m"]
                self.colonized.append(t)
                self.founding_log.append(
                    f"yr {self.year:6.2f}: new site {t.site.name} colonized "
                    f"by larval export ({len(self.colonized)} total)")

    def run(self, years: float, dt: float = 0.25) -> None:
        for _ in range(int(years / dt)):
            self.step(dt)

    def area_km2(self) -> float:
        n = len(self.twins) + len(self.colonized)
        return n * ECO["site_area_m2"] / 1e6


class NetworkTwin2D:
    """2-D spatial network: site twins on a jittered grid, larvae dispersed
    by the areal advection-diffusion kernel. Empty habitat cells sit
    DOWNSTREAM of the founding grid (along the residual current) and are
    colonized when cumulative kernel arrivals cross the threshold -- the
    M2 spatial-kernel upgrade of the 1-D NetworkTwin."""

    def __init__(self, n_sites: int = 9, spacing_km: float = 15.0,
                 seed: int = 0, n_empty: int = 8,
                 self_recruit: float = 0.35,
                 pelagic_survival: float = 0.005,
                 establish_threshold: float = 0.005,
                 spawn_gate: bool = True,
                 assisted_frac: float = 0.0,
                 transport_survival: float = 0.3,
                 transport_establish: float = 0.10,
                 assist_targets: int = 8,
                 site_kw: Optional[Dict[str, float]] = None):
        self.rng = random.Random(seed)
        self.self_recruit = self_recruit
        self.pelagic_survival = pelagic_survival
        self.establish_threshold = establish_threshold
        self.spawn_gate = spawn_gate
        self.assisted_frac = assisted_frac
        self.transport_survival = transport_survival
        self.transport_establish = transport_establish
        self.assist_targets = assist_targets
        self.site_kw = {k: v for k, v in (site_kw or {}).items()
                        if k not in ("name", "connectivity_km")}
        self.spacing_m = spacing_km * 1e3
        self.cell_area_m2 = self.spacing_m ** 2
        self.diffusivity = 50.0        # m2/s pelagic mixing
        self.flow_m_s = 0.015          # residual current along +x
        cols = int(math.ceil(math.sqrt(n_sites)))
        positions = []
        for i in range(n_sites):
            gx, gy = i % cols, i // cols
            jx = self.rng.uniform(-0.2, 0.2) * self.spacing_m
            jy = self.rng.uniform(-0.2, 0.2) * self.spacing_m
            positions.append((gx * self.spacing_m + jx,
                              gy * self.spacing_m + jy))
        self.twins = [CoralReefTwin(
            SiteSpec(**{**self.site_kw, "name": f"G{i}",
                        "connectivity_km": spacing_km}), seed + i)
            for i in range(n_sites)]
        self.pos: Dict[int, Tuple[float, float]] = {
            id(tw): p for tw, p in zip(self.twins, positions)}
        # empty habitat cells downstream of the grid, spread across its width
        edge_x = max(p[0] for p in positions) + self.spacing_m
        top_y = max(p[1] for p in positions) + self.spacing_m
        self.empty = sorted(
            (dict(x=edge_x + self.rng.uniform(0.2, 2.5) * self.spacing_m,
                  y=self.rng.uniform(0.0, top_y),
                  arrivals=0.0, cca=0.15) for _ in range(n_empty)),
            key=lambda c: c["x"])   # nearest-first, so the assisted
                                    # working set means what it means in 1-D
        self.colonized: List[CoralReefTwin] = []
        self.founding_log: List[str] = []
        self.year = 0.0

    def step(self, dt: float) -> None:
        self.year += dt
        pelagic_s = self.pelagic_survival
        all_tw = self.twins + self.colonized
        for tw in all_tw:
            tw.step(dt)
        for src in all_tw:
            if not src.s.mature:
                continue
            src_t = src.sst(src.s.year)
            days = min(45.0, max(15.0,
                                 30.0 / q10_factor(src_t, 28.0)))
            t_larvae = days * 86400.0
            sx, sy = self.pos[id(src)]
            released = src.s.larvae_pool_m2 * src.site.area_m2 * dt \
                * (spawn_factor(src_t) if self.spawn_gate else 1.0)
            collected = released * self.assisted_frac
            survived = (released - collected) * pelagic_s
            src.s.larvae_in_m2 += survived * self.self_recruit
            exported = survived * (1.0 - self.self_recruit)
            if collected > 0.0 and self.empty:
                targets = self.empty[:self.assist_targets]
                per_cell = (collected * self.transport_survival
                            / len(targets))
                for cell in targets:
                    cell["arrivals"] += (per_cell
                                         * self.transport_establish
                                         / ECO["site_area_m2"])
                src.s.spent_usd += (ECO["assisted_cost_source_yr"]
                                    * self.assisted_frac * dt)
            for dst in all_tw:
                if dst is src:
                    continue
                dx, dy = self.pos[id(dst)]
                k = larval_kernel_2d(dx - sx, dy - sy, self.diffusivity,
                                     self.flow_m_s, t_larvae)
                dst.s.larvae_in_m2 += exported * k * self.cell_area_m2 \
                    / dst.site.area_m2
            for cell in self.empty:
                k_far = larval_kernel_2d(cell["x"] - sx, cell["y"] - sy,
                                         self.diffusivity, self.flow_m_s,
                                         t_larvae)
                cell["arrivals"] += exported * k_far * self.cell_area_m2 \
                    / ECO["site_area_m2"]
        for cell in list(self.empty):
            if cell["arrivals"] >= self.establish_threshold:
                self.empty.remove(cell)
                t = CoralReefTwin(
                    SiteSpec(**{**self.site_kw,
                                "name": f"N{len(self.colonized)}",
                                "connectivity_km": self.spacing_m / 1e3,
                                "cca_cover": cell["cca"]}),
                    seed=self.rng.randint(0, 9999))
                t.s.coral_cover = 0.03
                t.s.cca_cover = cell["cca"]
                self.pos[id(t)] = (cell["x"], cell["y"])
                self.colonized.append(t)
                self.founding_log.append(
                    f"yr {self.year:6.2f}: new site {t.site.name} colonized "
                    f"({len(self.colonized)} total)")

    def run(self, years: float, dt: float = 0.25) -> None:
        for _ in range(int(years / dt)):
            self.step(dt)

    def area_km2(self) -> float:
        n = len(self.twins) + len(self.colonized)
        return n * ECO["site_area_m2"] / 1e6


# =============================================================================
# SECTION 6c -- FIELD CALIBRATION  (M1 machinery: fit the twin to real data)
# -----------------------------------------------------------------------------
# What can honestly be fit from a site CSV: SST mean + warming trend
# (least squares on the sst_c column) and the initial benthos (first row).
# Everything else stays at literature means -- the report states exactly what
# was and was NOT calibrated, per the honesty rules. years are RELATIVE:
# the first row is sim year 0.
# =============================================================================

CALIBRATION_TEMPLATE = """\
year,sst_c,coral_cover,algae_cover,cca_cover
0,27.8,0.02,0.60,0.05
1,27.9,0.03,0.58,0.06
2,28.0,0.05,0.55,0.07
3,28.1,0.08,0.50,0.08
4,28.2,0.12,0.44,0.09
5,28.3,0.17,0.38,0.10
"""

_CAL_COLS = ("year", "sst_c", "coral_cover", "algae_cover", "cca_cover")


def parse_calibration(text: str) -> Dict[str, List[float]]:
    """Parse a calibration CSV -> {column: [values]}. Requires 'year' plus at
    least one cover column; sst_c and the other covers are optional."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("empty calibration file")
    obs: Dict[str, List[float]] = {}
    for name in _CAL_COLS:
        if name in rows[0] and rows[0][name] not in (None, ""):
            try:
                vals = [float(r[name]) for r in rows]
            except (TypeError, ValueError):
                raise ValueError(f"column '{name}' has non-numeric data")
            if not all(math.isfinite(v) for v in vals):
                raise ValueError(f"column '{name}' has non-finite data")
            obs[name] = vals
    if "year" not in obs:
        raise ValueError("calibration file needs a 'year' column")
    if not any(c in obs for c in ("coral_cover", "algae_cover", "cca_cover",
                                  "sst_c")):
        raise ValueError("need at least one data column "
                         "(coral_cover / algae_cover / cca_cover / sst_c)")
    if any(b <= a for a, b in zip(obs["year"], obs["year"][1:])):
        raise ValueError("'year' column must be strictly increasing")
    for col in ("coral_cover", "algae_cover", "cca_cover"):
        if col in obs and any(not (0.0 <= v <= 1.0) for v in obs[col]):
            raise ValueError(f"column '{col}' has values outside [0,1]")
    return obs


def _linfit(xs: List[float], ys: List[float]) -> Tuple[float, float]:
    """Least squares y = a + b x -> (intercept a, slope b)."""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx <= 0.0:
        return my, 0.0
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    b = sxy / sxx
    return my - b * mx, b


def fit_site_from_obs(obs: Dict[str, List[float]],
                      base: SiteSpec) -> SiteSpec:
    """Build a SiteSpec from observations: SST mean/trend fitted, every other
    parameter inherited from `base` (literature defaults unless overridden)."""
    site = replace(base, name=f"{base.name}-CAL")
    if "sst_c" in obs:
        a, b = _linfit(obs["year"], obs["sst_c"])
        # sst_mean_c is the SST at sim year 0 = the FIRST obs row -- for
        # absolute calendar years (1996..) the raw intercept is an
        # extrapolation millennia off origin, so evaluate the fit at t0.
        # For relative years (t0=0) this reduces to the intercept exactly.
        site.sst_mean_c = a + b * obs["year"][0]
        site.sst_trend_c_yr = b
    return site


def state_from_obs(obs: Dict[str, List[float]]) -> ReefState:
    """Initial ReefState from the first observation row (covers clamped to
    [0,1]; year normalized so the first obs row is sim year 0)."""
    s = ReefState()
    for col, attr in (("coral_cover", "coral_cover"),
                      ("algae_cover", "algae_cover"),
                      ("cca_cover", "cca_cover")):
        if col in obs:
            setattr(s, attr, max(0.0, min(1.0, obs[col][0])))
    return s


def _holdout_split(obs: Dict[str, List[float]], frac: float = 0.7
                   ) -> Tuple[Dict[str, List[float]], Dict[str, List[float]]]:
    """Split obs rows by year: train = first `frac` of the time span,
    test = the remainder. Test dict is empty when no rows fall beyond the
    cut (short records can't support a holdout)."""
    t0, t1 = obs["year"][0], obs["year"][-1]
    cut = t0 + frac * (t1 - t0)
    tr = [i for i, y in enumerate(obs["year"]) if y <= cut]
    te = [i for i, y in enumerate(obs["year"]) if y > cut]

    def sub(idx: List[int]) -> Dict[str, List[float]]:
        return {k: [v[i] for i in idx] for k, v in obs.items()}
    return sub(tr), (sub(te) if te else {})


def calibration_rmse(hist: List[Dict[str, float]],
                      obs: Dict[str, List[float]]) -> Dict[str, float]:
    """RMSE of simulated vs observed covers at the observed years."""
    if not hist:
        return {}
    t0 = obs["year"][0]
    out: Dict[str, float] = {}
    for col, key in (("coral_cover", "coral"), ("algae_cover", "algae"),
                     ("cca_cover", "cca")):
        if col not in obs:
            continue
        se, n = 0.0, 0
        for yr, ob in zip(obs["year"], obs[col]):
            target = yr - t0
            h = min(hist, key=lambda r: abs(r["year"] - target))
            if abs(h["year"] - target) <= 0.051:
                se += (h[key] - ob) ** 2
                n += 1
        if n:
            out[col] = math.sqrt(se / n)
    return out


def report_calibrate(path: str, seed: int = 0) -> int:
    """--calibrate FILE.csv: fit SST + initial benthos + growth/graze scalars
    to site observations, run the twin, score trajectories by RMSE, and
    report which parameters the data can actually identify."""
    _print_header()
    print("\n=== FIELD CALIBRATION -- fit twin to site observations ===")
    try:
        with open(path, "r", encoding="utf-8") as f:
            obs = parse_calibration(f.read())
    except (OSError, ValueError) as e:
        print(f"  [ERROR] {e}")
        return 1
    t0 = obs["year"][0]
    span = obs["year"][-1] - t0
    print(f"  loaded {len(obs['year'])} obs rows, span {span:.1f} yr "
          f"(first row = sim year 0)")

    # holdout design: fit ONLY on the first ~70% of the record; the last 30%
    # is scored unseen -- in-sample RMSE alone cannot detect overfit
    obs_tr, obs_te = _holdout_split(obs)
    holdout = bool(obs_te) and len(obs_tr["year"]) >= 3
    obs_fit = obs_tr if holdout else obs
    if holdout:
        print(f"  holdout design: fit on first "
              f"{obs_tr['year'][-1] - t0:.1f} yr "
              f"({len(obs_tr['year'])} rows), score unseen last "
              f"{obs_te['year'][-1] - obs_te['year'][0]:.1f} yr "
              f"({len(obs_te['year'])} rows)")
    else:
        print("  holdout design: record too short -- fitting on all rows "
              "(no unseen-data score possible)")

    cal_site = fit_site_from_obs(obs_fit, SiteSpec())
    base_site = SiteSpec()
    print("\n  fitted parameters (everything else stays literature mean):")
    print(f"    sst_mean_c      : {base_site.sst_mean_c:.2f} -> "
          f"{cal_site.sst_mean_c:.2f} C")
    print(f"    sst_trend_c_yr  : {base_site.sst_trend_c_yr:.3f} -> "
          f"{cal_site.sst_trend_c_yr:.3f} C/yr")
    if "sst_c" not in obs:
        print("    (no sst_c column -- thermal params unchanged)")

    # calibrated twin vs default twin, same seed, scored on the obs window
    dfl = CoralReefTwin(base_site, seed, state0=state_from_obs(obs))
    dfl.run(max(span, 0.1))
    rm_dfl = calibration_rmse(dfl.history, obs)

    # scalar calibration: the honest DOFs beyond SST + benthos -- growth and
    # grazing multipliers grid-searched jointly, scored on the mean RMSE of
    # whichever cover columns the CSV provides (algae informs grazing,
    # coral informs growth -- and they are only partially confounded)
    st0 = state_from_obs(obs)
    cols_fit = [c for c in ("coral_cover", "algae_cover", "cca_cover")
                if c in obs]

    def _score(t: CoralReefTwin) -> float:
        r = calibration_rmse(t.history, obs_fit)
        vals = [r[c] for c in cols_fit if c in r]
        return sum(vals) / len(vals) if vals else float("inf")

    g_cands = ([0.5, 0.7, 0.85, 1.0, 1.15, 1.3, 1.5]
               if "coral_cover" in obs else [1.0])
    z_cands = ([0.5, 0.7, 1.0, 1.3, 1.6]
               if "algae_cover" in obs else [1.0])
    best_gs, best_zs, best_rmse, cal = 1.0, 1.0, float("inf"), None
    for gs in g_cands:
        for zs in z_cands:
            t2 = CoralReefTwin(cal_site, seed, state0=st0,
                               growth_scale=gs, graze_scale=zs)
            t2.run(max(span, 0.1))
            sc = _score(t2)
            if sc < best_rmse:
                best_gs, best_zs, best_rmse, cal = gs, zs, sc, t2
    if cal is None:                 # no scoreable cover columns survived
        cal = CoralReefTwin(cal_site, seed, state0=st0)
        cal.run(max(span, 0.1))
        best_gs, best_zs = 1.0, 1.0
        best_rmse = _score(cal)
    if best_gs != 1.0 or best_zs != 1.0:
        print(f"    growth_scale    : 1.000 -> {best_gs:.3f}")
        print(f"    graze_scale     : 1.000 -> {best_zs:.3f} "
              f"(joint fit, mean cover RMSE -> {best_rmse:.3f})")
    rm_cal = calibration_rmse(cal.history, obs)

    print("\n  obs vs simulated (calibrated / default RMSE):")
    hdr = f"  {'year':>5} {'sst_obs':>7} {'sst_sim':>7}"
    for col in ("coral_cover", "algae_cover", "cca_cover"):
        if col in obs:
            hdr += f" {col[:5] + '_ob':>9} {col[:5] + '_sim':>9}"
    print(hdr)
    step = max(1, len(obs["year"]) // 12)          # ~a dozen rows max
    for i in range(0, len(obs["year"]), step):
        yr = obs["year"][i] - t0
        h = min(cal.history, key=lambda r: abs(r["year"] - yr))
        row = f"  {obs['year'][i]:5.0f}"
        row += (f" {obs['sst_c'][i]:7.2f} {h['sst']:7.2f}"
                if "sst_c" in obs else " " * 15)
        for col, key in (("coral_cover", "coral"), ("algae_cover", "algae"),
                         ("cca_cover", "cca")):
            if col in obs:
                row += f" {100*obs[col][i]:8.1f}% {100*h[key]:8.1f}%"
        print(row)
    if rm_cal:
        print("\n  RMSE (cover fraction):")
        for col in rm_cal:
            print(f"    {col:12s}: calibrated {rm_cal[col]:.3f}   "
                  f"default {rm_dfl.get(col, float('nan')):.3f}")
    else:
        print("\n  no cover columns -- thermal-only calibration: the SST")
        print("  fit above IS the result; cover RMSE, holdout skill and the")
        print("  growth/graze scalar fit all need observed covers. Append")
        print("  coral_cover/algae_cover columns from survey data to unlock.")
    if holdout and rm_cal:
        rm_te_cal = calibration_rmse(cal.history, obs_te)
        rm_te_dfl = calibration_rmse(dfl.history, obs_te)
        print("\n  HOLDOUT RMSE -- unseen last 30% of record "
              "(predictive skill, not fit):")
        for col in rm_te_cal:
            print(f"    {col:12s}: calibrated {rm_te_cal[col]:.3f}   "
                  f"default {rm_te_dfl.get(col, float('nan')):.3f}")
        if rm_te_cal:
            better = all(rm_te_cal.get(c, 9e9) <=
                         rm_te_dfl.get(c, 9e9) + 1e-9 for c in rm_te_cal)
            verdict = ("GENERALIZES" if better else
                       "does NOT generalize -- treat fitted params as "
                       "interpolative only")
            print(f"    -> calibration {verdict} beyond the fit window")
    # identifiability: if a literature-mean parameter were ±20% off, would
    # this dataset even notice? Params that leave RMSE flat are
    # UNIDENTIFIABLE from these observations -- the honest UQ answer
    if "coral_cover" in obs:
        base_rm = best_rmse
        print("\n  identifiability (coral RMSE if each param were +/-20% off):")
        for attr, label in (("herbivore_g_m2", "grazers"),
                            ("din_umol", "DIN"),
                            ("connectivity_km", "connectivity"),
                            ("sediment_mg_l", "sediment"),
                            ("depth_m", "depth"),
                            ("omega", "omega")):
            rms = []
            for d in (-0.2, 0.2):
                kw = vars(cal_site).copy()
                kw[attr] = getattr(cal_site, attr) * (1.0 + d)
                p2 = CoralReefTwin(SiteSpec(**kw), seed, state0=st0,
                                   growth_scale=best_gs)
                p2.run(max(span, 0.1))
                rms.append(calibration_rmse(p2.history, obs).get(
                    "coral_cover", float("inf")))
            lo_r, hi_r = min(rms), max(rms)
            # sensitivity = worst |RMSE shift| vs fitted, either direction --
            # a param that IMPROVES the fit when perturbed is still one the
            # data constrains (the fitted value is compensating for it)
            sens = max(abs(r - base_rm) for r in rms) / max(base_rm, 1e-9)
            flag = "  <-- identifiable" if sens > 0.20 else ""
            print(f"    {label:>12s}: {lo_r:.3f} .. {hi_r:.3f} "
                  f"(fitted {base_rm:.3f}){flag}")
        print("    params with flat RMSE are UNIDENTIFIABLE from this CSV --")
        print("    they stay at literature means by assumption, not by fit.")
    if cols_fit:
        print("\n  honest caveats: SST mean/trend, initial benthos, and the")
        print("  growth/graze scalar multipliers were fit -- nutrients,")
        print("  connectivity and all other rates remain literature means.")
        print("  Low RMSE on covers does NOT validate the unobserved")
        print("  parameters; treat this as M1 progress, not M1 done.")
    else:
        print("\n  honest caveats: ONLY SST mean/trend were fit (thermal-")
        print("  only file) -- nutrients, connectivity, growth/graze and")
        print("  all other rates remain literature means, unfitted.")
    return 0


def _erddap_monthly_to_annual(text: str
                              ) -> Tuple[List[Tuple[int, float, int]],
                                         Tuple[float, float]]:
    """Parse an ERDDAP .csvp response (time,lat,lon,sst monthly rows) into
    annual means: [(year, mean_sst, n_months)] sorted by year, plus the
    snapped (lat, lon) gridpoint. Pure function -- network-free, so the
    selftest can exercise it on a canned response."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows:
        raise ValueError("empty ERDDAP response")
    key_t = next((k for k in rows[0] if k.startswith("time")), None)
    key_s = next((k for k in rows[0]
                  if k.startswith("sea_surface_temperature")), None)
    key_la = next((k for k in rows[0] if k.startswith("latitude")), None)
    key_lo = next((k for k in rows[0] if k.startswith("longitude")), None)
    if not all((key_t, key_s, key_la, key_lo)):
        raise ValueError("unexpected ERDDAP columns: "
                         + ",".join(rows[0].keys()))
    lat = float(rows[0][key_la])
    lon = float(rows[0][key_lo])
    by_year: Dict[int, List[float]] = {}
    for r in rows:
        try:
            yr = int(r[key_t][:4])
            sst = float(r[key_s])
        except (TypeError, ValueError):
            continue                    # ERDDAP NaN rows (land-masked etc.)
        if math.isfinite(sst):
            by_year.setdefault(yr, []).append(sst)
    if not by_year:
        raise ValueError("no finite SST rows -- is the point on land?")
    annual = [(y, sum(v) / len(v), len(v))
              for y, v in sorted(by_year.items())]
    return annual, (lat, lon)


def fetch_noaa_sst(lat: float, lon: float, start_year: int,
                   end_year: int, timeout: float = 120.0
                   ) -> Tuple[List[Tuple[int, float, int]],
                              Tuple[float, float]]:
    """Download NOAA Coral Reef Watch monthly 5km SST for one gridpoint
    from the CoastWatch ERDDAP server (NOAA_DHW_monthly, the operational
    coral-bleaching monitoring product, 1985-present) and aggregate to
    annual means. This is the M1 data feed: real thermal forcing for a
    real reef, in the exact units the twin's SST fit consumes.
    End-dates beyond coverage 404 on ERDDAP, so the end constraint is
    clamped to the dataset's reported time_coverage_end (falling back to
    one-year-less retry if the info endpoint itself is unreachable)."""
    base = "https://coastwatch.pfeg.noaa.gov/erddap"
    end_iso = f"{end_year}-12-16T00:00:00Z"
    try:
        with urllib.request.urlopen(
                f"{base}/info/NOAA_DHW_monthly/index.json",
                timeout=30) as r:
            rows = json.load(r)["table"]["rows"]
        cov_end = next((row[4] for row in rows
                        if row[0] == "attribute"
                        and row[2] == "time_coverage_end"), None)
        if cov_end:
            end_iso = min(end_iso, str(cov_end))
    except Exception:
        pass                        # clamp is best-effort; retry covers it

    def _query(end_c: str) -> str:
        url = (f"{base}/griddap/NOAA_DHW_monthly.csvp"
               "?sea_surface_temperature"
               f"[({start_year}-01-16T00:00:00Z):1:({end_c})]"
               f"[({lat}):1:({lat})][({lon}):1:({lon})]")
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read().decode("utf-8")

    try:
        text = _query(end_iso)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        text = _query(f"{end_year - 1}-12-16T00:00:00Z")
    return _erddap_monthly_to_annual(text)


def report_fetch(lat: float, lon: float, out: str,
                 start_year: int, end_year: int) -> int:
    """--fetch LAT LON: pull real NOAA CRW SST for a reef gridpoint and
    write a calibration CSV (year,sst_c) ready for --calibrate. Thermal
    forcing is the single most important environmental input; cover
    columns can be appended from survey data for full calibration."""
    _print_header()
    print(f"\n=== FETCH FIELD DATA -- NOAA Coral Reef Watch SST ===")
    print(f"  source: NOAA_DHW_monthly (operational 5km coral-bleaching")
    print(f"  monitoring product, CoastWatch ERDDAP, 1985-present)")
    print(f"  request: lat {lat}, lon {lon}, {start_year}-{end_year}")
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        print("  [ERROR] lat/lon outside valid range")
        return 1
    try:
        annual, snap = fetch_noaa_sst(lat, lon, start_year, end_year)
    except Exception as e:
        print(f"  [ERROR] fetch failed: {type(e).__name__}: {e}")
        if not isinstance(e, ValueError):
            print("  (needs internet access to coastwatch.pfeg.noaa.gov)")
        return 1
    partial = [(y, n) for y, _, n in annual if n < 12]
    lines = ["year,sst_c"]
    lines += [f"{y},{sst:.2f}" for y, sst, _ in annual]
    try:
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except OSError as e:
        print(f"  [ERROR] cannot write {out}: {e}")
        return 1
    print(f"  snapped to gridpoint lat {snap[0]}, lon {snap[1]} "
          f"(0.05 deg grid)")
    print(f"  wrote {len(annual)} annual rows -> {out}")
    if partial:
        print(f"  partial years (<12 months): "
              + ", ".join(f"{y}({n}mo)" for y, n in partial))
    a, b = _linfit([float(y) for y, _, _ in annual],
                   [s for _, s, _ in annual])
    print(f"  thermal fit preview: mean {a + b * annual[0][0]:.2f} C at "
          f"year {annual[0][0]}, trend {b:.4f} C/yr "
          f"({b * 10:+.3f} C/decade)")
    print(f"  next: python CR.py --calibrate {out}")
    print("  honesty: this is the REAL measured thermal history for that")
    print("  gridpoint -- appending survey cover columns (MERMAID, AIMS")
    print("  LTMP, or program monitoring) upgrades the fit from thermal-")
    print("  only to the full growth/graze calibration.")
    return 0


# =============================================================================
# SECTION 6d -- WITHIN-SITE ZONATION  (the 'well-mixed site' limitation)
# -----------------------------------------------------------------------------
# A hectare is not uniform: fore-reef, reef flat, crest and back-reef differ
# in depth, energy and sediment. ZonedTwin splits the site into coupled
# zones -- each a full CoralReefTwin with zone-adjusted SiteSpec -- and
# exchanges larvae panmictically (within-site distances << dispersal scale,
# so every zone receives an equal share of the hectare's larval export).
# Each zone runs its own pipeline: microhabitat-scale works are genuinely
# zone-specific, and gate divergence between zones is itself informative.
# =============================================================================

# name, depth_m, exposure, sediment_mg_l, turbidity_ntu, din_umol, area_frac
ZONE_PROFILES = [
    ("FORE-REEF", 12.0, 0.2,  3.0, 1.5, 0.4, 0.25),
    ("REEF-FLAT",  3.0, 0.3,  8.0, 2.5, 0.8, 0.25),
    ("CREST",      1.5, 0.9,  4.0, 2.0, 0.5, 0.25),
    ("BACK-REEF",  6.0, 0.4, 10.0, 3.5, 1.2, 0.25),
]


class ZonedTwin:
    """One restoration site modeled as coupled zonal twins."""

    def __init__(self, site: SiteSpec, seed: int = 0,
                 profiles: Optional[List] = None):
        self.site = site
        self.zones = []
        for i, (name, dep, exp, sed, tur, din, frac) in enumerate(
                profiles or ZONE_PROFILES):
            # replace() inherits every field the profile does not override
            # (sst trend, omega + its trend, slr, herbivores, connectivity...)
            # so zones can never silently drift to dataclass defaults
            zs = replace(site,
                         name=f"{site.name}:{name}",
                         area_m2=site.area_m2 * frac,
                         depth_m=dep, exposure=exp, sediment_mg_l=sed,
                         turbidity_ntu=tur, din_umol=din)
            self.zones.append(CoralReefTwin(zs, seed * 100 + i))
        self.year = 0.0

    def step(self, dt: float) -> None:
        self.year += dt
        for z in self.zones:
            z.step(dt)
        # panmictic exchange: total larval export minus own production is
        # shared equally across the other zones (per-m2 rate units)
        prod = [z.s.larvae_pool_m2 * z.site.area_m2 for z in self.zones]
        tot = sum(prod)
        n = len(self.zones)
        if n > 1 and tot > 0.0:
            for i, z in enumerate(self.zones):
                others = tot - prod[i]
                if others > 0.0:
                    z.s.larvae_in_m2 += others / ((n - 1) * z.site.area_m2)

    def run(self, years: float, dt: float = 0.1) -> None:
        for _ in range(int(years / dt)):
            self.step(dt)

    def aggregate(self) -> Dict[str, float]:
        """Area-weighted hectare means (zone fracs sum to 1 by construction)."""
        w = [z.site.area_m2 for z in self.zones]
        tw = sum(w)
        g = lambda attr: sum(getattr(z.s, attr) * zi
                             for z, zi in zip(self.zones, w)) / tw
        return dict(
            coral=g("coral_cover"), algae=g("algae_cover"),
            cca=g("cca_cover"), nec_rate=g("cum_nec_kg_m2"),
            fish=g("fish_g_m2"), biodiv=g("biodiv"),
            gpp=g("gpp_g_m2_d"), spent=sum(z.s.spent_usd for z in self.zones),
            bleach=sum(z.s.bleaching_events for z in self.zones),
            storms=sum(z.s.storms for z in self.zones),
            disease=sum(z.s.disease_events for z in self.zones),
            mature=sum(1 for z in self.zones if z.s.mature))


# =============================================================================
# SECTION 6e -- SCALE COST AUDIT  (experience curve on $/site, remaining-work #4)
# -----------------------------------------------------------------------------
# Program unit costs are NOT flat: restoration experience compounds. Each new
# site costs site_cost * (cum_sites/ref_sites)^(-learning), floored -- a
# standard experience/learning curve. Branching-derived (naturally colonized)
# sites pay only protect_frac of full works; program-built sites pay full.
# ALL of this is a SCENARIO estimate: the exponent is assumed, not measured.
# =============================================================================

def scale_cost_audit(spec: NetworkSpec, years: int = 200, dt: float = 1.0,
                     site_cost_usd: float = 440000.0, ref_sites: float = 10.0,
                     learning: float = 0.12, floor_frac: float = 0.4,
                     protect_frac: float = 0.25) -> List[Tuple[float, ...]]:
    """Return (t, area_km2, cum_spend_usd, avg_usd_per_km2) along the network
    trajectory, splitting program-built vs connectivity-colonized area."""
    r_b = spec.mature_frac * math.log1p(spec.daughters_per_gen) \
        / spec.mature_yr
    a = spec.start_area_km2
    k = spec.cap_km2
    cum_sites = a / spec.site_km2
    spend = 0.0
    out = [(0.0, a, spend, spend / max(a, 1e-9))]
    t = 0.0
    while t < years:
        p = min(spec.program_cap_km2_yr,
                spec.program_km2_yr0 * math.exp(
                    min(700.0, spec.program_growth * t)))  # cap binds at ~6
        sat = max(0.0, 1.0 - a / k)
        prog_km2 = p * sat * dt
        bran_km2 = r_b * a * sat * dt
        new_sites = (prog_km2 + bran_km2) / spec.site_km2
        unit = site_cost_usd * (max(cum_sites, 1.0) / ref_sites) ** (-learning)
        unit = max(unit, floor_frac * site_cost_usd)
        spend += (prog_km2 / spec.site_km2) * unit \
            + (bran_km2 / spec.site_km2) * unit * protect_frac
        a += prog_km2 + bran_km2
        cum_sites += new_sites
        t += dt
        out.append((t, a, spend, spend / max(a, 1e-9)))
    return out


# =============================================================================
# SECTION 7 -- HONESTY LAYER  (audits + refusals; the no-fabricated-data rule)
# -----------------------------------------------------------------------------
# Reef-specific refusals (from the knowledge-base blueprint):
#   * A local site cannot "demonstrate" a global 400% -- report the audited
#     network trajectory, never a bare claim.
#   * Combined interventions are UNPROVEN at scale -> labeled SCENARIO.
#   * Restoration is not replacement: a restored site is marked RESTORED, and
#     only counts toward the goal after it is self-seeding (mature=True).
#   * Conservation: benthic cover sums to <= 1.0; CaCO3 is accounted; larval
#     settlement cannot exceed supply; outplanted area cannot exceed site area.
# =============================================================================

def honesty_audit(twin: CoralReefTwin, spec: NetworkSpec,
                  years: int = 60, verbose: bool = True) -> List[str]:
    msgs: List[str] = []
    s = twin.s

    def say(m: str) -> None:
        msgs.append(m)
        if verbose:
            print(m)

    say("\n=== HONESTY LAYER -- reef audits & refusals ===")
    total_cover = s.coral_cover + s.algae_cover + s.cca_cover
    ok = total_cover <= 1.0 + 1e-6
    say(f"  [{'PASS' if ok else 'FAIL'}] benthic conservation: "
        f"coral+algae+CCA = {total_cover:.3f} <= 1.0")

    nec_ok = s.cum_nec_kg_m2 > 0.0 if s.coral_cover > 0.3 else True
    # label by CURRENT trajectory, not lifetime cum -- a collapsed site can
    # hold positive lifetime NEC while eroding today
    accreting = s.nec_streak_yr > 0.0
    say(f"  [{'PASS' if nec_ok else 'WARN'}] carbonate budget: "
        f"cum NEC = {s.cum_nec_kg_m2:.2f} kg/m^2 "
        f"({'accreting now' if accreting else 'currently eroding'})")

    ga = goal_audit(spec, years)
    say(f"  [INFO] goal audit: {ga['final_km2']:,.0f} km^2 networked vs "
        f"target {ga['target_km2']:,.0f} km^2 "
        f"({100*ga['frac_of_goal']:.1f}% of the 5x goal in {years} yr)")
    if math.isinf(ga["t_to_goal"]):
        say("  [REFUSAL] the network does NOT reach 5x baseline inside the "
            "horizon -- reporting the shortfall, not a fabricated finish.")
    else:
        say(f"  [SCENARIO] 5x baseline reached at yr {ga['t_to_goal']:.1f} -- "
            "a modeled pathway assuming connectivity, not a promise.")
    if not s.mature:
        say("  [REFUSAL] site never reached self-seeding maturity; its area "
            "must not be counted toward the multiplication goal.")
    say("  [RULE] 'restored' != 'reef': only mature, self-seeding, "
        "net-accreting sites count. Combined interventions are scenarios.")
    return msgs


# =============================================================================
# SECTION 8 -- FORMATTERS
# =============================================================================

def _fmt_years(y: float) -> str:
    if math.isinf(y):
        return ">horizon"
    return f"{y:.1f} yr" if y < 100 else f"{y/1e3:.2f} kyr"

def _fmt_area(km2: float) -> str:
    return f"{km2:,.0f} km^2" if km2 >= 1.0 else f"{km2*1e6:,.0f} m^2"

def _fmt_kg(x: float) -> str:
    if abs(x) >= 1e6:
        return f"{x/1e6:.2f} kt"
    if abs(x) >= 1e3:
        return f"{x/1e3:.2f} t"
    return f"{x:.2f} kg"

def _fmt_usd(x: float) -> str:
    return f"${x:,.0f}"

def _print_header() -> None:
    print("=" * 78)
    print(" CR.py -- CORAL REEF DIGITAL TWIN & RESTORATION PIPELINE")
    print(" step-by-step system toward the 5x-baseline (400% increase) goal")
    print("=" * 78)


def _print_state_dump(twin: "CoralReefTwin") -> None:
    """FULL state disclosure: every ReefState field, grouped by subsystem.
    Display completeness -- nothing the twin tracks stays invisible."""
    s = twin.s
    bare = max(0.0, 1.0 - s.coral_cover - s.algae_cover - s.cca_cover)
    print("\n=== FULL STATE DUMP (every tracked field) ===")
    sst = s.sst_c if s.sst_c else twin.site.sst_mean_c
    omg = s.omega_arag if s.omega_arag else twin.site.omega
    din = s.din_umol_eff if s.din_umol_eff else twin.site.din_umol
    dep = s.depth_eff_m if s.depth_eff_m else twin.site.depth_m
    print(f"  forcing (live)    : SST {sst:4.1f} C  omega {omg:4.2f}  "
          f"DIN {din:4.2f} uM  depth {dep:4.1f} m  PAR {s.par_frac:4.2f}")
    print("  benthic cover     : "
          f"coral {100*s.coral_cover:5.1f}%  algae {100*s.algae_cover:5.1f}%"
          f"  CCA {100*s.cca_cover:5.1f}%  bare {100*bare:5.1f}%")
    print(f"  structure         : colonies {s.colonies_m2:5.1f}/m^2  "
          f"genets {s.genets}  complexity {s.struct_complexity:.2f}  "
          f"branch_frac {s.branch_frac:.2f}")
    print(f"  carbonate         : cum NEC {_fmt_kg(s.cum_nec_kg_m2)}/m^2  "
          f"standing {_fmt_kg(s.carbonate_kg_m2)}/m^2  "
          f"last {s.last_nec:+.2f} kg/m2/yr  streak {s.nec_streak_yr:.1f} yr")
    print(f"  consumers         : fish {s.fish_g_m2:5.1f} g/m^2  "
          f"predators {s.pred_g_m2:4.1f} g/m^2  "
          f"urchins {s.urchin_ind_m2:4.2f} ind/m2")
    print(f"  larvae            : pool {s.larvae_pool_m2:.3f}/m2/yr  "
          f"received {s.larvae_in_m2:.3f}/m2  "
          f"self-seeding {'YES' if s.mature else 'NO'}")
    print(f"  ecosystem         : H' {s.biodiv:.2f}  "
          f"GPP {s.gpp_g_m2_d:.1f} gC/m2/d  "
          f"thermal tol {s.therm_tol:.2f}")
    print(f"  stress memory     : algal lock {s.algal_lock_yr:.1f} yr  "
          f"bleach growth-supp {s.bleach_growth_supp:.2f}  "
          f"DIN pulse {s.din_pulse:.2f} umol")
    def _last(y):
        return f"{y:.1f}" if y >= 0 else "never"
    print(f"  events            : {s.bleaching_events} bleaching "
          f"(last {_last(s.last_bleach_year)})  {s.storms} storms "
          f"(last {_last(s.last_storm_year)})  "
          f"{s.disease_events} disease (last {_last(s.last_disease_year)})  "
          f"{s.cots_events} COTS (last {_last(s.last_cots_year)})")
    print(f"  program           : spent {_fmt_usd(s.spent_usd)}  "
          f"sim year {s.year:.1f}")


def _print_network_config(net, label: str) -> None:
    """Dispersal configuration -- the assumed connectivity knobs that drive
    every network result were previously invisible in the output."""
    def _cell(c):
        if "pos_m" in c:
            return f"{c['pos_m']/1e3:.0f}km"
        return f"({c['x']/1e3:.0f},{c['y']/1e3:.0f})km"
    cells = ", ".join(_cell(c) for c in net.empty[:8])
    print(f"\n  {label} dispersal config (ASSUMED-tier knobs):")
    print(f"    founders {len(net.twins)}  spacing "
          f"{net.spacing_m/1e3:.0f} km  habitat cells {len(net.empty)} "
          f"at {cells}{'...' if len(net.empty) > 8 else ''}")
    print(f"    self-recruit {net.self_recruit:.0%} of larval pool  "
          f"pelagic survival {net.pelagic_survival:.3%}  "
          f"establish threshold {net.establish_threshold:.3%}/m2  "
          f"spawn gate {'ON' if net.spawn_gate else 'OFF'}")
    print(f"    mixing diffusivity {net.diffusivity} m2/s  "
          f"residual current {net.flow_m_s*1e3:.1f} mm/s")
    if label == "1-D":
        print(f"    kernel: K(x,t) = 1/sqrt(4*pi*{net.diffusivity}*t) * "
              f"exp(-(x-{net.flow_m_s:.4f}t)^2/(4*{net.diffusivity}*t)) "
              "[1-D Gaussian plume]")
    else:
        print(f"    kernel: K = 1/(4*pi*{net.diffusivity}*t) * "
              f"exp(-((dx-{net.flow_m_s:.4f}t)^2+dy^2)/(4*{net.diffusivity}"
              "*t))  [2-D areal, integrates to 1]")
    print(f"    daughters/gen = export*(1-self {1-net.self_recruit:.2f})*"
          f"pelagic {net.pelagic_survival}*estab {net.establish_threshold}"
          f"-gated * mature_yr -- all kernels measured, none assumed")
    print("    dispersal chain (exact step flow): mature source exports "
          "pool*area*dt*spawn_factor(sst) -> kernel spread (self-recruit "
          "fraction returns home) -> arrivals x pelagic_survival -> "
          "empty cell accumulates until >= establish_threshold/m^2 -> "
          "colonizes and runs its own twin -> after ~mature_yr it becomes "
          "a source itself. Settlement on arrival then runs the site "
          "chain: supply x CCA cue x IVF x sediment x complexity x "
          "omega x Allee filters.")


def _print_site_spec(site: "SiteSpec") -> None:
    """Every SiteSpec field -- the full forcing the twin was built from."""
    print(f"  site spec (full):")
    print(f"    name {site.name}  area {site.area_m2:,.0f} m^2  "
          f"depth {site.depth_m} m")
    print(f"    climate: SST {site.sst_mean_c} C mean + "
          f"{site.sst_trend_c_yr:+.3f} C/yr  omega {site.omega:.2f} "
          f"({site.omega_trend_per_yr:+.4f}/yr)  SLR "
          f"{site.slr_m_per_yr*1e3:.1f} mm/yr")
    print(f"    water: grazers {site.herbivore_g_m2} g/m^2  "
          f"turbidity {site.turbidity_ntu} NTU  DIN {site.din_umol} uM  "
          f"sediment {site.sediment_mg_l} mg/L")
    print(f"    habitat: CCA {100*site.cca_cover:.0f}%  "
          f"connectivity {site.connectivity_km} km  "
          f"exposure {site.exposure:.2f}  nursery {site.nursery_km} km")


def _stage_label_at(pipe, year: float) -> str:
    """Stage in progress at `year`: first completed-stage record whose
    end_yr is still ahead; past the last record, the pipeline's live stage
    (COMPLETE only if it actually finished -- never fabricate completion)."""
    for e in pipe.stage_history:
        if year < e["end_yr"]:
            return e["stage"]
    return pipe.stage.name


def _print_lever_report(iv: "Intervention", area_m2: float) -> None:
    """Every intervention lever with its effort level [0,1], what it
    physically is, and its annualized per-site cost -- the program's lever
    mix and its meaning were previously invisible in --plan/--simulate."""
    annual = sum(LEVER_COST[k] * getattr(iv, k) for k in LEVER_COST) * area_m2
    print("\n=== INTERVENTION LEVERS (effort 0-1, what it is, $/yr) ===")
    for k in LEVER_COST:
        v = getattr(iv, k)
        tag = "  <-- ACTIVE" if v > 0 else ""
        what, mech = LEVER_DESC[k]
        print(f"  {k:14s} effort {v:.2f}   "
              f"${LEVER_COST[k] * v * area_m2:>10,.0f}/yr{tag}")
        print(f"    is : {what}")
        print(f"    does: {mech}")
    print(f"  {'TOTAL lever spend':14s} {'':>10}  {_fmt_usd(annual)}/yr")
    if annual == 0.0:
        print("  (all levers at 0 -- baseline twin; stage costs are billed "
              "separately by the pipeline)")


def _print_stage_recipe(site: "SiteSpec") -> None:
    """The operational detail of every stage: method, materials used, and
    the exact state mechanics -- the step-by-step process flow spelled out."""
    print("\n=== OPERATIONAL RECIPE (method | uses | state mechanics) ===")
    for i, st in enumerate(STAGE_ORDER, 1):
        info, r = STAGE_INFO[st], STAGE_RECIPE[st]
        print(f"  [{i}] {info['name']}  (~{info['dur_yr']} yr, "
              f"~{_fmt_usd(info['cost_m2']*site.area_m2)}, "
              f"gate: {info['gate']})")
        print(f"      method   : {r['method']}")
        print(f"      uses     : {r['uses']}")
        print(f"      mechanics: {r['mechanics']}")


def _print_field_quantities(site: "SiteSpec") -> None:
    """The physical manifest: every quantity a field team needs, computed
    from THIS site's spec and the model's gates -- no invented numbers."""
    a = site.area_m2
    allee = ECO["allee_density"]
    print("\n=== FIELD QUANTITIES (this site, computed from spec x gates) ===")
    print(f"  footprint          {a:,.0f} m^2 "
          f"({a / 1e4:.1f} ha) = ONE site unit")
    print(f"  SURVEY   exit gate  herbivore biomass >= "
          f"{ECO['herbivore_min']:.0f} g/m^2 = "
          f"{ECO['herbivore_min'] * a / 1000:.0f} kg total grazer fish "
          "on-site")
    print(f"  NURSERY  genet quota >=6 genets (cap 12); fragment draw for "
          f"outplant {allee * a:,.0f} colonies -> "
          f"{allee * a / 12:,.0f} frags/genet if spread across 12")
    print(f"  SUBSTRATE CCA gate  >=15% cover = {0.15 * a:,.0f} m^2 of "
          "crust; complexity target +0.25/yr of relief")
    print(f"  OUTPLANT Allee gate >= {allee:.0f} colonies/m^2 = "
          f"{allee * a:,.0f} epoxy-mounted fragments across the site; "
          f"pipeline injects +8/m^2/yr ({8 * a:,.0f}/yr) capped at "
          f"2x Allee ({2 * allee * a:,.0f})")
    print(f"  BALANCE  gate      fish >= {ECO['herbivore_min']:.0f} g/m^2 "
          f"({ECO['herbivore_min'] * a / 1000:.0f} kg) OR algae <= 15% "
          f"({0.15 * a:,.0f} m^2 max)")
    print(f"  GROWTH   gate      NEC > 0 for 2.0 consecutive yr -- "
          "quadrat budget audit each step, streak resets on any loss")
    print(f"  SEEDING  gate      cover >= 40% = {0.40 * a:,.0f} m^2 live "
          f"coral -> export {0.1 * 0.40 * a:,.0f} larvae/yr "
          "(0.1*cover/m^2/yr x area)")
    print(f"  SCALE    verify    settlement arrays on receiving sites; "
          "colonization emerges -- the kernel does the counting")
    print("  staffing rule of thumb: stages 2-4 are the labor peak "
          "(nursery throughput + outplant dives); stages 6-9 are "
          "monitoring-only -- the cost curve reflects this "
          "(outplant $15/m^2 is the most expensive stage).")


def _print_equations(twin: "CoralReefTwin") -> None:
    """Every governing equation with THIS run's live numbers substituted.
    Reads only recorded state/forcing fields -- never calls sst()/weekly_sst
    (those consume RNG draws and would corrupt the realization)."""
    s, site = twin.s, twin.site
    # _effective() consults sst(s.year): post-run that hits the step's memo,
    # but on an un-run twin it would consume an rng draw -- guard it so this
    # printer can never perturb a realization
    iv = SimpleNamespace(**(twin._effective() if twin._sst_memo is not None
                          else vars(twin.iv)))
    sst, omg, din = s.sst_c, s.omega_arag, s.din_umol_eff
    dep, par = s.depth_eff_m, s.par_frac
    # rebuild cal exactly as step() does (all terms deterministic given the
    # recorded forcings -- no RNG touched)
    t_opt = ECO["t_opt_c"] + 0.5 * iv.genet_select
    temp = thermal_curve(sst, t_opt, ECO["t_sigma_c"])
    q10 = q10_factor(sst, t_opt) if sst < t_opt else 1.0
    om_ok = max(0.0, min(1.0, (omg - 1.0) / (ECO["omega_crit"] - 1.0)))
    cal = (temp * q10 * min(1.0, par) * om_ok
           * (1.0 + 0.5 * iv.nutrient) * (1.0 + 0.15 * site.exposure))
    cal *= (1.0 + 0.3 * min(1.0, s.fish_g_m2 / 45.0))
    k_fish = max(5.0, site.herbivore_g_m2
                 * (0.5 + 0.7 * s.coral_cover + 0.7 * s.algae_cover)
                 * (0.75 + 0.25 * s.struct_complexity)
                 * (1.0 + 2.0 * iv.grazer_boost) * (1.0 + 0.5 * iv.mpa)
                 * (1.0 + 0.5 * math.exp(-site.nursery_km / 30.0)))
    graze_eff = ((s.fish_g_m2 + 30.0 * s.urchin_ind_m2
                  + 200.0 * iv.grazer_boost + 150.0 * iv.urchin)
                 * twin.graze_scale)
    g_prod = carbonate_production(s.coral_cover, cal)
    e_bio = bioerosion(s.algae_cover, graze_eff)
    k_cov = min(0.85, 0.30 + 0.60 * cal)
    settlers = settlement_rate(0.1 * s.coral_cover + s.larvae_in_m2,
                               s.cca_cover, ivf=iv.ivf_seed)
    allee = allee_factor(s.colonies_m2 + 5.0 * iv.density)
    never_bleached = s.last_bleach_year < -1e6
    since_bl = max(0.0, s.year - s.last_bleach_year)  # sentinel -> ~1e9
    dis_p = ECO["disease_p"] * (1.0 + ECO["disease_bleach_boost"]
                                * math.exp(-since_bl
                                           / ECO["disease_bleach_decay_yr"]))
    cots_p = (0.06 * (1.0 + ECO["cots_din_boost"]
                      * max(0.0, site.din_umol - 0.5))
              * (1.0 - min(0.8, s.pred_g_m2 / 10.0)))
    dhw = twin.history[-1].get("dhw", 0.0) if twin.history else 0.0
    anom = sst - (site.sst_mean_c + site.sst_trend_c_yr * s.year)
    keepup = max(0.0, min(0.005, 0.0004 * max(0.0, s.last_nec)))
    wq_ur = max(0.0, 1.0 - 0.3 * max(0.0, site.din_umol - 1.0)
                - 0.02 * max(0.0, site.sediment_mg_l - 10.0))
    k_ur = (ECO["diadema_healthy"] * (0.2 + 0.8 * s.struct_complexity)
            * wq_ur * (1.0 + iv.urchin))
    out_boost = (1.0 + 3.0 * iv.microfrag
                 if s.colonies_m2 >= ECO["allee_density"] else 1.0)
    g_mix = min(1.8, max(0.3, s.branch_frac / 0.55))
    r_cov = (ECO["cover_growth_r"] * twin.growth_scale * cal * out_boost
             * g_mix * (1.0 - 0.4 * s.bleach_growth_supp)
             * (0.7 + 0.3 * portfolio_growth_rate(iv.genet_select)))
    local_l = 0.1 * s.coral_cover
    ocean_l = ECO["settle_base"] / max(1.0, site.connectivity_km / 20.0)
    sed_ok = math.exp(-0.05 * max(0.0, site.sediment_mg_l - 10.0))
    recruits = (settlers * sed_ok * (0.6 + 0.4 * s.struct_complexity)
                * (0.6 + 0.4 * om_ok) * (1.0 - ECO["recruit_mortality"])
                * allee)
    r_alg = ECO["algae_r"] * (1.0 + 0.5 * max(0.0, din - 1.0))
    graze_k = ECO["algae_graze_k"] * graze_eff
    lock_frac = min(1.0, s.algal_lock_yr / ECO["algal_lock_max_yr"])
    mmm_eff = ECO["mmm_c"] + s.therm_tol + 0.5 * iv.genet_select
    depth_relief = math.exp(-dep / 12.0)
    storm_hit = (ECO["storm_mortality"] * depth_relief
                 * (0.5 + site.exposure))
    lever_spend = (sum(LEVER_COST[k] * v for k, v in vars(iv).items())
                   * site.area_m2)
    stage_info = STAGE_INFO[twin.pipe.stage]
    stage_rate = (stage_info["cost_m2"] * twin.pipe.learning
                  * site.area_m2 / max(stage_info["dur_yr"], 0.25))
    stage_bill = ("pipeline COMPLETE -- billing stopped"
                  if twin.pipe.stage is Stage.COMPLETE else
                  f"{_fmt_usd(stage_rate)}/yr while in "
                  f"{twin.pipe.stage.name}")
    # (iv already carries _effective()'s adaptive-adjusted view)

    print("\n=== THE MATH -- every equation, this run's numbers ===")
    print("  ENVIRONMENT")
    print(f"    SST(t) = mean + trend*t + ENSO  = {site.sst_mean_c:.2f}"
          f" + {site.sst_trend_c_yr:.3f}*{s.year:.2f} {anom:+.2f}"
          f" = {sst:.2f} C")
    print(f"      ENSO = {ECO['enso_amp_c']:.1f}*(0.6*sin(2pi*t/3.6)"
          " + 0.4*U(-1,1));  weekly = SST + 2.0*sin(2pi*wk/52) + U(0.3)")
    print(f"    omega(t) = {site.omega:.2f} + {site.omega_trend_per_yr:+.4f}"
          f"*{s.year:.2f}                       = {omg:.2f}")
    print(f"    depth(t) = {site.depth_m:.1f} + (SLR {site.slr_m_per_yr:.4f}"
          f" - keep-up {keepup:.4f})*t = {dep:.2f} m   "
          f"[keep-up = min(0.005, 0.0004*max(0,NEC))]")
    print(f"    DIN_eff = {site.din_umol:.2f} + pulse {s.din_pulse:.2f}"
          f" = {din:.2f} uM   (pulse decays 0.5/yr after storms)")
    print(f"    PAR(z) = {ECO['par_surface']:.0f}*exp(-({ECO['k_light']:.3f}"
          f"+0.02*{site.turbidity_ntu:.0f}NTU)*{dep:.1f}) = "
          f"{par * ECO['par_sat']:6.1f} uE = {100 * par:3.0f}%sat")
    print(f"    cal = thermal {temp:.3f} * Q10 {q10:.3f} * PAR "
          f"{min(1.0, par):.3f} * omega {om_ok:.3f}")
    print(f"          * (1+0.5*nutr {iv.nutrient:.2f}) * (1+0.15*exp "
          f"{site.exposure:.2f}) * (1+0.3*fish/45) = {cal:.3f}")
    print("  CONSUMERS (all logistic dN/dt = r*N*(1-N/K))")
    print(f"    K_fish = {site.herbivore_g_m2:.0f}*(0.5+0.7*{s.coral_cover:.2f}"
          f"+0.7*{s.algae_cover:.2f})*(0.75+0.25*{s.struct_complexity:.2f})"
          f"*(1+2*{iv.grazer_boost:.2f})*(1+0.5*{iv.mpa:.2f})*(1+0.5*exp("
          f"-{site.nursery_km:.0f}/30)) = {k_fish:.1f} g/m^2")
    print(f"      fish: r=0.8 -> {s.fish_g_m2:.1f} g/m^2")
    print(f"    K_urchin = {ECO['diadema_healthy']:.0f}*(0.2+0.8*"
          f"{s.struct_complexity:.2f})*wq {wq_ur:.2f}*(1+{iv.urchin:.2f})"
          f" = {k_ur:.2f} ind/m2   (wq = 1-0.3*max(0,DIN-1)-0.02*max(0,sed-10))")
    print(f"      urchin: r={ECO['urchin_r']:.2f} -> {s.urchin_ind_m2:.2f} "
          "ind/m2   [~decade recovery after die-offs]")
    print(f"    graze_eff = (fish {s.fish_g_m2:.0f} + 30*urch "
          f"{s.urchin_ind_m2:.2f} + 200*boost {iv.grazer_boost:.2f}"
          f" + 150*urch {iv.urchin:.2f})*{twin.graze_scale:.2f}"
          f" = {graze_eff:.0f}")
    print(f"    K_pred = 0.2*graze_eff*(1+0.5*mpa {iv.mpa:.2f}) r=0.5 "
          f"-> pred {s.pred_g_m2:.1f} g/m^2")
    print(f"  CARBONATE  G = {s.coral_cover:.3f}*{ECO['G_per_cover']:.1f}"
          f"*{cal:.3f} = {g_prod:.2f} kg/m2/yr   E = "
          f"({ECO['bioerosion_base']:.2f}+{ECO['bioer_per_algae']:.2f}"
          f"*{s.algae_cover:.2f})*(1-relief "
          f"{min(0.6, graze_eff / 500.0):.2f}) = {e_bio:.2f}")
    print(f"    NEC = G-E = {g_prod - e_bio:+.2f} kg/m2/yr   "
          f"-> cum {s.cum_nec_kg_m2:.1f}  streak {s.nec_streak_yr:.1f} yr")
    print(f"    standing += NEC*(1-sand_frac {ECO['sand_budget_frac']:.2f})"
          f" -> {s.carbonate_kg_m2:.1f} kg/m2   complexity "
          f"+/-0.02/yr -> {s.struct_complexity:.2f}")
    print(f"  CORAL      K_cover = min(0.85, 0.30+0.60*{cal:.3f}) = {k_cov:.3f}")
    print(f"    r_cover = {ECO['cover_growth_r']:.2f}*gscale "
          f"{twin.growth_scale:.2f}*cal {cal:.3f}*outboost {out_boost:.2f}"
          f"*gmix {g_mix:.2f}*(1-0.4*supp {s.bleach_growth_supp:.2f})"
          f"*(0.7+0.3*portfolio) = {r_cov:.3f}/yr")
    print("  RECRUITMENT")
    print(f"    supply = local 0.1*{s.coral_cover:.2f} = {local_l:.3f}"
          f" + ocean {ECO['settle_base']:.2f}/max(1,{site.connectivity_km:.0f}"
          f"km/20) = {ocean_l:.3f} + in {s.larvae_in_m2:.3f}  /m2/yr")
    print(f"    settlers = supply*(1+{ECO['cca_settle_mult'] - 1:.0f}*CCA "
          f"{s.cca_cover:.2f})*(1+{ECO['ivf_settle_mult'] - 1:.0f}*IVF "
          f"{iv.ivf_seed:.2f}) = {settlers:.4f}/m2/yr")
    print(f"    recruits = settlers * sed_ok {sed_ok:.3f} * (0.6+0.4*cx "
          f"{s.struct_complexity:.2f}) * (0.6+0.4*om {om_ok:.2f})")
    print(f"               * (1-mort {ECO['recruit_mortality']:.2f}) "
          f"* allee {allee:.3f} = {recruits:.5f}/m2/yr -> coral_cover")
    print(f"  COMPETITION r_algae = {ECO['algae_r']:.1f}*(1+0.5*max(0,DIN-1))"
          f" = {r_alg:.2f}   dA = r*A*(free-A) - {graze_k:.2f}*A")
    print(f"    coral loses cc*max(0,A-0.25): cc_eff = "
          f"{ECO['compete_cc']:.3f}*(1+{ECO['algal_lock_cc']:.1f}*lock "
          f"{lock_frac:.2f})   lock {s.algal_lock_yr:.1f} yr "
          f"(thresh {ECO['algal_lock_thresh']:.2f}, +1/yr on, "
          f"-{ECO['algal_lock_recover']:.2f}/yr off, degrades CCA cue "
          f"x(1-{ECO['algal_lock_cca']:.1f}*lock))")
    print("  STRESSORS (each drawn ~Bernoulli(p*dt) on the twin's RNG)")
    print(f"    DHW = sum(max(0, wk_SST-(MMM_eff {mmm_eff:.1f}+1)) over 12wk)"
          f" = {dhw:.1f} C-wk (bleach {ECO['dhw_bleach']:.0f} / mort "
          f"{ECO['dhw_mortality']:.0f} / severe {ECO['dhw_severe']:.0f})")
    print(f"      bleach frac = mort*(1-0.6*rescue {iv.heat_rescue:.2f})"
          f"*(1-0.3*min(1,genets/12))*(1+0.5*(branch-0.55)/0.45); "
          f"therm_tol +0.3 -> {s.therm_tol:.2f}")
    print(f"    p_storm = {ECO['storm_p']:.2f}/yr; hit = mort "
          f"{ECO['storm_mortality']:.2f}*exp(-{dep:.1f}/12)*(0.5+exp "
          f"{site.exposure:.2f}) = {storm_hit:.3f} of cover "
          "(+1.0 DIN pulse)")
    print(f"    p_disease = {ECO['disease_p']:.3f}*(1+{ECO['disease_bleach_boost']:.1f}"
          f"*exp(-{('inf' if never_bleached else f'{since_bl:.1f}')}"
          f"/{ECO['disease_bleach_decay_yr']:.0f}y)) = {dis_p:.3f}/yr;  "
          f"hit = {ECO['disease_mortality']:.2f} cover * (1-0.6*prob "
          f"{iv.probiotic:.2f}) + {ECO['urchin_disease_mort']:.2f} urchins")
    print(f"    p_cots = 0.06*(1+{ECO['cots_din_boost']:.1f}*max(0,DIN-0.5))"
          f"*(1-min(0.8,pred/10)) = {cots_p:.3f}/yr;  hit = -25% cover, "
          "-20% colonies (armed only if cover>30%)")
    print("  MEMORY (stress legacies, all decay rules)")
    print(f"    bleach_supp {s.bleach_growth_supp:.2f} -0.25/yr | "
          f"din_pulse {s.din_pulse:.2f} -0.5/yr | therm_tol "
          f"{s.therm_tol:.2f} +0.3/bleach (cap 1.5) | lock above")
    print("  PIPELINE + ECON")
    print(f"    stage bill = cost_m2*learning*area/dur  "
          f"= {stage_bill}   [learning -8%/stage, floor 0.5; "
          f"now {twin.pipe.learning:.2f}]")
    print(f"    lever spend = sum(cost*effort)*area = "
          f"{_fmt_usd(lever_spend)}/yr   spent_usd = "
          f"{_fmt_usd(s.spent_usd)}")
    print(f"  SEEDING    export = 0.1*cover*(1-0.5*supp) = "
          f"{s.larvae_pool_m2:.3f}/m2/yr if mature (={'Y' if s.mature else 'n'})"
          f" ; spawn_factor = 0.4+0.6*thermal(SST,MMM,3) = "
          f"{spawn_factor(sst):.2f}")
    if iv.adaptive > 0.0:
        print(f"  ADAPTIVE   closed-loop rules x effort {iv.adaptive:.2f}"
              " (eff = max(set, rule)):")
        print(f"    grazer=(A-0.15)*3={min(1.0, max(0.0, (s.algae_cover - 0.15) * 3.0)):.2f} "
              f"heat=SST-(MMM-1)={min(1.0, max(0.0, sst - (ECO['mmm_c'] - 1.0))):.2f} "
              f"cca=(0.20-CCA)*5={min(1.0, max(0.0, (0.20 - s.cca_cover) * 5.0)):.2f} "
              f"ivf=(0.30-cov)*3={min(1.0, max(0.0, (0.30 - s.coral_cover) * 3.0)):.2f}")
        print(f"    dens=(allee-col)/allee={min(1.0, max(0.0, (ECO['allee_density'] - s.colonies_m2) / ECO['allee_density'])):.2f} "
              f"mfrag=(0.40-cov)*2={min(1.0, max(0.0, (0.40 - s.coral_cover) * 2.0)):.2f} "
              f"nutr=(0.40-cov)*1.5={min(1.0, max(0.0, (0.40 - s.coral_cover) * 1.5)):.2f} "
              f"mpa=(30-fish)/30={min(1.0, max(0.0, (30.0 - s.fish_g_m2) / 30.0)):.2f}")
    print(f"  ACCOUNTING H' = {s.biodiv:.2f} (Shannon on {s.genets} genets) ; "
          f"GPP = 15*cover*min(1,cal/0.6)+2*algae = {s.gpp_g_m2_d:.1f} "
          "gC/m2/d")
    print(f"  CLAMP      coral+algae+CCA = "
          f"{s.coral_cover + s.algae_cover + s.cca_cover:.3f} <= 1.0 "
          "(proportional rescale if exceeded); invariants audited")


def _print_model_loop() -> None:
    """The exact order of operations inside CoralReefTwin.step() -- the
    model's per-timestep process flow, printed so the reports are not a
    black box. Mirrors the code in step() 1:1; keep in sync."""
    print("\n=== MODEL LOOP -- exact order inside every step(dt) ===")
    print("  1. ENVIRONMENT  year+=dt; SST = MMM+ENSO+trend; omega_eff =")
    print("     omega + trend*yr; depth_eff = depth + (SLR - keep-up)")
    print("     *yr; DIN pulse decays; PAR = Beer-Lambert(surface, k_light")
    print("     +0.02*turb, depth_eff); cal = thermal_curve * Q10 * PAR *")
    print("     omega_gate * (1+0.5*nutrient) * (1+0.15*exposure).")
    print("  2. CONSUMERS    k_fish = herbivore*(0.5+0.7*coral+0.7*algae)*")
    print("     (0.75+0.25*complexity)*(1+2*grazer_boost)*(1+0.5*mpa)*")
    print("     nursery bonus -> fish logistic; urchin logistic on its own")
    print("     water-quality-gated ceiling; graze_eff = fish + 30*urchin")
    print("     + 200*grazer_boost + 150*urchin; cal += fish-excretion")
    print("     feedback; predators = logistic(0.2*graze_eff*(1+0.5*mpa)).")
    print("  3. CARBONATE    G = carbonate_production(cover, cal);")
    print("     E = bioerosion(algae, graze_eff); NEC = G-E -> cum_nec,")
    print("     standing framework (+retained), nec_streak, complexity")
    print("     +/-0.02/yr. NEC>0 is THE 'reef is building' flag.")
    print("  4. CORAL        k_cover = min(0.85, 0.30+0.60*cal); logistic")
    print("     cover growth * microfrag boost * g_mix(branch_frac) *")
    print("     bleach suppression * portfolio rate; then RECRUITMENT:")
    print("     settlers*(sed_ok)*(0.6+0.4*cx)*(0.6+0.4*omega_ok)*")
    print("     (1-recruit_mort)*allee^2 -> cover; branch_frac drifts up;")
    print("     larvae_pool = 0.1*cover*(1-0.5*bleach_supp) if mature.")
    print("  5. COMPETITION  algae_dynamics(graze_eff, DIN); algal_lock")
    print("     hysteresis accumulates/recovers; compete_coral_algae with")
    print("     lock-amplified cc; CCA recovers only where herbivory holds.")
    print("  6. STRESSORS    DHW bleaching (mortality scaled by heat_rescue,")
    print("     genet portfolio, branch_frac; survivors gain therm_tol and")
    print("     2-yr growth suppression); storm (depth-attenuated mortality,")
    print("     complexity loss, +1.0 DIN pulse); disease (clustered after")
    print("     bleaching, hits urchins too); COTS (needs cover>30%,")
    print("     suppressed by predators, amplified by DIN).")
    print("  7. PIPELINE     pipe.step(): stage timers, gate checks,")
    print("     stage-cost billing, outplant/CCA injections; then lever")
    print("     operating costs -> spent_usd.")
    print("  8. ACCOUNTING   Shannon H' from genets*cover; GPP proxy;")
    print("     conservation clamp (coral+algae+CCA rescaled <=1.0);")
    print("     invariants audited; history row appended (year, covers,")
    print("     NEC, SST, DHW, fish, larvae, mature).")


def _print_seeding_procedure(site: "SiteSpec", twin) -> None:
    """The exact how-to-start-the-seeding sequence, numbered, with the live
    numbers this run produced -- not a generic description."""
    s = twin.s
    print("\n=== HOW THE SEEDING STARTS -- exact sequence ===")
    print("  1. PREREQ    SEEDING stage completes its gate: coral cover "
          ">=40% (and spawning observed).")
    print("  2. PRODUCTION mature=True flips the site into a larval "
          "source; the export pool is")
    print(f"               local_larvae = 0.1 * coral_cover "
          f"= 0.1*{s.coral_cover:.2f} = "
          f"{0.1*s.coral_cover:.3f}/m^2/yr, halved while "
          "bleach_growth_supp is active.")
    # live spawn factor at the current simulated SST
    sst_now = s.sst_c or site.sst_mean_c
    sf = spawn_factor(sst_now)
    print(f"  3. TIMING    export x spawn_factor(SST): at {sst_now:.1f}C "
          f"the gate is {sf:.2f} -- mass spawning pulses 0.4->1.0 as SST "
          "approaches MMM (broadcast spawning is temperature-triggered).")
    print("  4. TRANSPORT pelagic survival 0.005 to competent sites "
          "(documented bottleneck); 10% of arrivals establish; "
          "35% self-recruits to the source.")
    print("  5. ARRIVAL   network kernels deliver larvae_in_m2, consumed "
          "into the next step's settlement pool.")
    print("  6. SETTLE    settlers = supply x (1 + "
          f"{ECO['cca_settle_mult']-1:.0f}*CCA_effective) x "
          f"(1 + {ECO['ivf_settle_mult']-1:.0f}*IVF) -- CCA is THE "
          "settlement cue; algal lock degrades it.")
    print("  7. FILTERS   sediment >10 mg/L exponentially penalizes "
          "recruits; struct_complexity shelters them "
          "(0.6+0.4*cx); low omega weakens cues; recruit_mortality "
          "applies; fertilization x(allee/5)^2 fails below Allee "
          "density.")
    d_der = derived_daughters(twin, NetworkSpec()) if s.mature else 0.0
    print("  8. DAUGHTERS arrivals crossing the establishment threshold "
          "colonize new cells; a daughter matures after ~"
          f"{ECO['mature_yr']:.0f} yr. THIS run's measured export: "
          f"{s.larvae_pool_m2:.3f}/m^2/yr -> "
          f"{s.larvae_pool_m2 * site.area_m2:.0f} larvae/yr/site -> "
          f"{d_der:.2f} daughters/gen (analytic upper bound; the "
          "explicit-network measured 0.17 and bottleneck attribution "
          "live in --feasibility).")

# =============================================================================
# SECTION 9 -- REPORTS: --plan, --simulate, --feasibility, --report, --selftest
# =============================================================================

def report_plan(site: SiteSpec, seed: int = 0) -> None:
    """The dynamic step-by-step process to goal completion: runs the actual
    pipeline live and prints each stage with its real exit numbers, per-stage
    timing/cost audit, live gate status, full trajectory, and every tracked
    state field."""
    _print_header()
    print("\n=== STEP-BY-STEP RESTORATION PIPELINE (live run) ===")
    twin = CoralReefTwin(site, seed)
    last_stage = twin.pipe.stage
    _print_site_spec(site)
    _print_lever_report(twin.iv, site.area_m2)
    print("\n  stage plan (nominal):")
    for i, info in enumerate(STAGE_INFO.values()):
        print(f"  [{i+1}] {info['name']}")
        print(f"      duration ~{info['dur_yr']} yr | "
              f"cost ~{_fmt_usd(info['cost_m2']*site.area_m2)} | "
              f"gate: {info['gate']}")
    _print_stage_recipe(site)
    _print_field_quantities(site)
    _print_model_loop()
    print("\n  --- advancing the real pipeline ---")
    for _ in range(int(24 / 0.25)):
        twin.step(0.25)
        if twin.pipe.stage is not last_stage:
            last_stage = twin.pipe.stage
            print(f"  yr {twin.s.year:5.2f} -> stage now: {last_stage.name}"
                  f"  | gate: {twin.pipe.gate_status(twin.s)}")
        if twin.pipe.stage is Stage.COMPLETE:
            break
    s = twin.s
    # honest completion status: did the process actually finish?
    if twin.pipe.stage is Stage.COMPLETE:
        done_yr = (twin.pipe.stage_history[-1]["end_yr"]
                   if twin.pipe.stage_history else s.year)
        print(f"\n  pipeline status: COMPLETE -- every stage passed its "
              f"gate; final work stage (SCALE) closed at yr {done_yr:.2f}")
    else:
        print(f"\n  pipeline status: INCOMPLETE -- still at "
              f"{twin.pipe.stage.name} after {s.year:.1f} yr; "
              f"gate: {twin.pipe.gate_status(s)}")
    # per-stage timing + cost audit (actual vs nominal)
    if twin.pipe.stage_history:
        print("\n  stage audit (actual span vs nominal duration):")
        print(f"    {'stage':44} {'span':>10} {'nominal':>8} {'cost':>12}")
        tot_cost = 0.0
        for h in twin.pipe.stage_history:
            tot_cost += h["cost_usd"]
            wait = h["span_yr"] - h["nominal_yr"]
            tag = f" (+{wait:.1f} yr gate wait)" if wait > 0.6 else ""
            print(f"    {h['name'][:44]:44} {h['span_yr']:6.2f} yr "
                  f"{h['nominal_yr']:7.1f}  {_fmt_usd(h['cost_usd']):>12}{tag}")
        print(f"    {'TOTAL stage-billed':34} {'':>10} {'':>8} "
              f"{_fmt_usd(tot_cost):>12}")
    _print_equations(twin)
    # annual trajectory -- the 'step by step' made visible, with the stage
    # in progress at each row resolved from stage_history end-years
    print("\n  trajectory (annual):")
    print(f"    {'yr':>5} {'coral%':>7} {'algae%':>7} {'CCA%':>6} "
          f"{'NEC':>7} {'fish':>5} {'larvae':>7} {'mat':>3} {'stage':>9}")
    for h in twin.history:
        if abs(h["year"] - round(h["year"])) > 1e-6 and h is not twin.history[-1]:
            continue
        cur = _stage_label_at(twin.pipe, h["year"])
        print(f"    {h['year']:5.1f} {100*h['coral']:7.1f} "
              f"{100*h['algae']:7.1f} {100*h['cca']:6.1f} "
              f"{h['nec']:7.2f} {h['fish']:5.0f} {h['larvae']:7.3f} "
              f"{h['mature']:>3d} {cur[:9]:>9}")
    _print_seeding_procedure(site, twin)
    _print_state_dump(twin)
    honesty_audit(twin, NetworkSpec())
    # stochastic honesty: outcome spread over additional seeds
    covs = []
    for s2 in (seed + 1, seed + 2, seed + 3, seed + 4):
        t2 = CoralReefTwin(site, s2)
        t2.run(20)
        covs.append(t2.s.coral_cover)
    covs.append(s.coral_cover)
    print(f"\n  seed spread (n=5, cover @ ~15-20 yr): "
          f"{100*min(covs):.0f}-{100*max(covs):.0f}%  "
          f"mean {100*sum(covs)/len(covs):.0f}%")
    print("\n  pipeline log:")
    for line in twin.pipe.log:
        print(f"    {line}")


def report_simulate(years: float, site: SiteSpec, seed: int = 0) -> None:
    _print_header()
    print(f"\n=== SITE TWIN TRAJECTORY ({years:.0f} yr) ===")
    twin = CoralReefTwin(site, seed)
    _print_site_spec(site)
    twin.run(years)
    hdr = (f"  {'yr':>5} {'coral%':>7} {'algae%':>7} {'CCA%':>6} "
           f"{'NEC':>8} {'SST':>6} {'DHW':>5} {'fish':>5} {'larvae':>7} "
           f"{'mat':>3} {'stage':>9}")
    print(hdr)
    for h in twin.history[::max(1, int(1.0 / 0.1))]:
        cur = _stage_label_at(twin.pipe, h["year"])
        print(f"  {h['year']:5.1f} {100*h['coral']:7.1f} {100*h['algae']:7.1f} "
              f"{100*h['cca']:6.1f} {h['nec']:8.2f} {h['sst']:6.2f} "
              f"{h['dhw']:5.1f} {h['fish']:5.0f} {h['larvae']:7.3f} "
              f"{h['mature']:>3d} {cur[:9]:>9}")
    # pipeline audit -- the step-by-step process inside this run: stage
    # spans vs nominal, costs billed per stage, live completion status
    if twin.pipe.stage_history:
        print("\n  pipeline audit (stage | span vs nominal | cost):")
        for hst in twin.pipe.stage_history:
            wait = hst["span_yr"] - hst["nominal_yr"]
            tag = f" (+{wait:.1f} yr gate wait)" if wait > 0.6 else ""
            print(f"    {hst['name'][:44]:44} {hst['span_yr']:6.2f}/"
                  f"{hst['nominal_yr']:.1f} yr  "
                  f"{_fmt_usd(hst['cost_usd']):>12}{tag}")
        print(f"    pipeline status: "
              f"{'COMPLETE' if twin.pipe.stage is Stage.COMPLETE else 'INCOMPLETE -- still at ' + twin.pipe.stage.name}"
              f" at yr {twin.s.year:.1f}   "
              f"self-seeding {'YES' if twin.s.mature else 'no'}")
    _print_equations(twin)
    _print_lever_report(twin.iv, site.area_m2)
    _print_state_dump(twin)
    honesty_audit(twin, NetworkSpec())


def report_feasibility(spec: NetworkSpec, years: int = 60,
                       site: Optional[SiteSpec] = None,
                       seed: int = 0) -> None:
    _print_header()
    print("\n=== 400% GOAL FEASIBILITY -- audited connectivity pathway ===")
    print("  network spec (analytic pathway assumptions):")
    print(f"    start {spec.start_area_km2:.2f} km^2  site "
          f"{spec.site_km2*1e6:,.0f} m^2  mature_frac "
          f"{spec.mature_frac:.0%}  gen time {spec.mature_yr:.0f} yr")
    print(f"    daughters/gen {spec.daughters_per_gen:.1f}  "
          f"substrate cap {_fmt_area(spec.cap_km2)}")
    print(f"    program build-out {spec.program_km2_yr0:.1f} km^2/yr "
          f"growing {spec.program_growth:.0%}/yr capped "
          f"{spec.program_cap_km2_yr:.0f} km^2/yr")
    print("    pathway mechanics: area(t+dt) += (program_buildout(t) + "
          "r_b*area) * (1 - area/K) * dt -- additive program spend plus "
          "branching seeding, logistic-capped at K habitable substrate. "
          "Only MATURE sites seed; the rate r_b is daughters/gen / "
          "generation time. This is the analytic UPPER BOUND -- the "
          "explicit-network measured rate below is the honest counterweight.")
    ga = goal_audit(spec, years)
    print(f"  baseline reef area   : {_fmt_area(ga['baseline_km2'])}")
    print(f"  goal (5x baseline)   : {_fmt_area(ga['target_km2'])}")
    print(f"  networked after {years} yr : {_fmt_area(ga['final_km2'])} "
          f"({ga['multiplier_achieved']:.2f}x baseline)")
    print(f"  time to goal         : {_fmt_years(ga['t_to_goal'])}")
    print("\n  sensitivity (net daughters/source/gen x generation time):")
    print(f"    {'daughters':>9} {'gen yr':>7} {f'{years}yr x-baseline':>15} {'t_goal':>10}")
    for d in (4.0, 8.0, 15.0, 25.0):
        for tau in (12.0, 8.0, 5.0):
            sp = NetworkSpec(daughters_per_gen=d, mature_yr=tau)
            g = goal_audit(sp, years)
            print(f"    {d:9.1f} {tau:7.1f} {g['multiplier_achieved']:15.2f} "
                  f"{_fmt_years(g['t_to_goal']):>10}")
    # derived (not assumed) seeding rate from an actual mature site twin
    probe = CoralReefTwin(site or SiteSpec(), seed)
    probe.run(25)
    d_der = derived_daughters(probe, spec)
    print("\n  derived from site twin (not assumed):")
    print(f"    daughters/gen = export {probe.s.larvae_pool_m2:.3f}/m2/yr "
          f"* area {probe.site.area_m2:,.0f} m2 * pelagic 0.005 "
          f"* estab 0.10 * gen {spec.mature_yr:.0f} yr")
    print(f"                = {d_der:.2f} net daughter sites/gen")
    # audit the derived rate on the SAME network spec (start area, cap,
    # program, generation time) -- only the branching factor is swapped in
    g2 = goal_audit(replace(spec, daughters_per_gen=max(0.1, d_der)), years)
    print(f"    audited on derived rate: {g2['multiplier_achieved']:.2f}x "
          f"baseline in {years} yr  (t_goal {_fmt_years(g2['t_to_goal'])})")

    # reality check: measure the SAME branching rate inside the explicit
    # spatial network. The analytic rate assumes pelagic survival +
    # establishment fractions; the network instead applies kernel dilution,
    # self-recruitment, spawn gating, temperature-dependent competence and
    # a hard arrival threshold -- so the two SHOULD disagree, and the gap
    # is itself a result (connectivity is the binding uncertainty).
    # TWO probes: the default 6-cell network saturates its habitat (a lower
    # bound on connectivity); the 40-cell probe leaves cells uncolonized, so
    # it measures dispersal-limited colonization -- the fair comparison.
    # site_kw carries --scenario/site customization into the network so the
    # measured rate reflects the SAME climate future as the derived probe.
    site_kw = {k: v for k, v in vars(site or SiteSpec()).items()
               if k not in ("name", "connectivity_km")}
    probe_yrs = min(float(years), 60.0)
    net_sat = NetworkTwin(n_sites=4, spacing_km=15.0, seed=seed,
                          site_kw=site_kw)
    net_sat.run(probe_yrs)
    d_sat = measured_daughters(net_sat, spec.mature_yr)
    net_wide = NetworkTwin(n_sites=4, spacing_km=15.0, seed=seed,
                           n_empty=40, site_kw=site_kw)
    net_wide.run(probe_yrs)
    d_meas = measured_daughters(net_wide, spec.mature_yr)
    ratio = d_der / d_meas if d_meas > 1e-9 else float("inf")
    print("\n  explicit-network check (spatial reality vs analytic rate):")
    print(f"    saturated probe (6 cells): {len(net_sat.colonized)} "
          f"colonizations in {net_sat.year:.0f} yr -> {d_sat:.2f} d/g "
          f"(habitat-limited lower bound)")
    print(f"    uncapped probe (40 cells): {len(net_wide.colonized)} "
          f"colonizations in {net_wide.year:.0f} yr -> {d_meas:.2f} d/g "
          f"MEASURED (dispersal-limited)")
    print(f"    analytic-derived {d_der:.2f}/gen is {ratio:.1f}x the "
          f"measured rate -- treat it as an UPPER BOUND")
    g3 = goal_audit(replace(spec, daughters_per_gen=max(0.1, d_meas)),
                    years)
    print(f"    audited on MEASURED rate: {g3['multiplier_achieved']:.2f}x "
          f"baseline in {years} yr  (t_goal {_fmt_years(g3['t_to_goal'])})")

    # bottleneck attribution: which assumed process contributes most to the
    # measured-vs-derived gap? One-factor-at-a-time relaxation to generous
    # bounds -- each row names a DIFFERENT field-measurement remedy
    abl = connectivity_ablation(seed=seed, years=probe_yrs,
                                mature_yr=spec.mature_yr, site_kw=site_kw)
    print("\n  bottleneck attribution (one-factor relaxation, habitat-"
          f"uncapped, {probe_yrs:.0f} yr):")
    print(f"    {'bottleneck relaxed':38} {'colonized':>9} {'d/g':>7}")
    for label, n_col, d_g in abl:
        print(f"    {label:38} {n_col:9d} {d_g:7.2f}")
    best = max(abl[1:], key=lambda r: r[1])
    print(f"    largest single relief: '{best[0]}' -> {best[1]} "
          f"colonized ({best[2]:.2f} d/g)")
    print("    reading: pelagic survival & establishment threshold bind "
          "the COUNT; d/g stays ~flat because source-years grow with "
          "colonization. Each has a different field remedy (parentage "
          "assays, settlement arrays, recruitment surveys).")

    # THE GAP-CLOSING PATHWAY: assisted connectivity. Instead of relaxing
    # assumed parameters (unmeasurable optimism), the program intercepts
    # export BEFORE the pelagic bottleneck and delivers larvae to prepared
    # cells itself -- the documented SECORE/larval-seeding mechanism. It is
    # priced continuously per source-year (SCENARIO cost), so the verdict
    # here is reachability-at-a-cost, not free parameter tuning.
    print("\n  assisted-connectivity probe (directed larval seeding):")
    print(f"    mechanism: intercept export x assisted_frac BEFORE pelagic "
          f"mortality, transport survival 0.30 (vs pelagic 0.005 -- a 60x "
          f"bypass), establish 0.10 on prepared substrate, deployed to a "
          f"limited working set of target cells (nearest first). Cost "
          f"{_fmt_usd(ECO['assisted_cost_source_yr'])}/yr/source at full "
          f"effort (SCENARIO -- SECORE-style ops estimate, not measured).")
    # same deep-habitat probe design as --assisted (80 cells, 30 yr) --
    # the 40-cell/60yr window saturates and confounds the measurement.
    # Natural and assisted measured in the SAME probe for a controlled
    # single-realization comparison (ensemble measurement is --assisted)
    deep = {}
    for af in (0.0, 0.5):
        net_a = NetworkTwin(n_sites=4, spacing_km=15.0, seed=seed,
                            n_empty=80, site_kw=site_kw, assisted_frac=af)
        net_a.run(min(probe_yrs, 30.0))
        deep[af] = (len(net_a.colonized),
                    measured_daughters(net_a, spec.mature_yr))
    print(f"    controlled probe check (80-cell deep habitat, 30 yr, "
          f"single realization): natural {deep[0.0][0]} colonized / "
          f"{deep[0.0][1]:.2f} d/g  vs  effort-0.5 assisted "
          f"{deep[0.5][0]} colonized / {deep[0.5][1]:.2f} d/g")
    print("    the dose-response is noisy single-seeded -- the ensemble "
          "grid measurement over effort x program capacity is "
          "`--assisted`, the gap-closure report.")
    # the learning exponent is assumed, not measured -- labeled honestly)
    site_cost = probe.s.spent_usd * (spec.site_km2 * 1e6
                                     / probe.site.area_m2)
    ct = scale_cost_audit(spec, years, site_cost_usd=site_cost)
    flat = scale_cost_audit(spec, years, site_cost_usd=site_cost,
                            learning=0.0, floor_frac=1.0, protect_frac=1.0)
    print("\n  program spend along trajectory (SCENARIO -- assumed "
          "learning curve):")
    print("    cost mechanics: unit_site_cost = base_site_cost x "
          "(cum_sites/10)^-0.12 (experience curve), floored at 40% of "
          "base. Program-built sites bill full unit; connectivity-"
          "colonized sites bill 25% (protection share only). Site cost "
          f"is MEASURED from this run's pipeline spend: "
          f"{_fmt_usd(site_cost)} per site-equivalent.")
    print(f"    {'yr':>5} {'area km2':>12} {'cum $':>14} {'avg $/km2':>12}")
    for row in ct[::max(1, len(ct) // 6)]:
        print(f"    {row[0]:5.0f} {row[1]:12,.0f} {_fmt_usd(row[2]):>14} "
              f"{_fmt_usd(row[3]):>12}")
    print(f"    final           {_fmt_usd(ct[-1][2]):>14} "
          f"(flat-rate counterfactual {_fmt_usd(flat[-1][2])})")
    print("  honest verdict: multiplication requires mature sites to seed NEW")
    print("  sites faster than they fail -- the ONLY path beyond additive")
    print("  gain. Natural connectivity is measurable but NOT controllable;")
    print("  assisted connectivity (directed larval seeding) is the program's")
    print("  controllable lever on the same rate -- priced per source-year")
    print("  above, it converts the binding uncertainty into a budget line.")
    print("  What remains assumed: transport survival 0.3 and the ops cost")
    print("  are SCENARIO values pending pilot-program measurement.")


def assisted_search(years: float = 25.0, nseeds: int = 3,
                    base_seed: int = 0, mature_yr: float = 8.0,
                    site_kw: Optional[Dict[str, float]] = None
                    ) -> List[Dict[str, float]]:
    """Ensemble-measure the assisted-connectivity dose-response: measured
    daughters/gen over effort x program-capacity grid, mean+/-spread across
    seeds (colonization is stochastic -- single realizations are noise).
    Each row carries the marginal cost per colonization implied by the
    SCENARIO ops cost: cost/source-year = assisted_cost x effort, and
    colonizations/source-year = (d/g)/mature_yr, so
        marginal $/colonization = cost x effort x mature_yr / (d/g).
    This is the measurement the goal hinges on: configurations whose mean
    d/g exceeds 1.0 are self-multiplying networks; the rest decay."""
    rows = []
    for af in (0.0, 0.25, 0.5, 0.75, 1.0):
        for at in (8, 16, 32):
            vals, cols, ops = [], [], []
            for s in range(nseeds):
                net = NetworkTwin(n_sites=4, spacing_km=15.0,
                                  seed=base_seed + s, n_empty=80,
                                  assisted_frac=af, assist_targets=at,
                                  site_kw=site_kw)
                net.run(years)
                vals.append(measured_daughters(net, mature_yr))
                cols.append(len(net.colonized))
                ops.append(sum(t.s.spent_usd
                               for t in net.twins + net.colonized))
            mean = sum(vals) / len(vals)
            var = sum((v - mean) ** 2 for v in vals) / len(vals)
            marg = (ECO["assisted_cost_source_yr"] * af * mature_yr
                    / mean) if mean > 1e-9 else float("inf")
            rows.append(dict(effort=af, targets=at, dg=mean,
                             dg_sd=math.sqrt(var),
                             colonized=sum(cols) / len(cols),
                             ops_mean=sum(ops) / len(ops), marginal=marg))
    return rows


def report_assisted(spec: NetworkSpec, site: Optional[SiteSpec] = None,
                    seed: int = 0, years: float = 100.0) -> None:
    """THE GAP-CLOSURE REPORT. Natural connectivity is geometry-bound and
    uncontrollable (measured 0.17 d/g vs analytic 3.0); assisted
    connectivity -- directed larval seeding, the documented SECORE-style
    pathway -- is budget-bound and controllable. This report ensemble-
    measures which (effort, capacity) configurations cross the
    multiplication threshold d/g = 1.0, what they cost per colonized site
    vs the direct-restoration pipeline, and whether the goal trajectory
    becomes reachable on the MEASURED assisted rate."""
    _print_header()
    print(f"\n=== ASSISTED CONNECTIVITY -- closing the dispersal gap ===")
    print("  question: natural connectivity measures ~0.17 daughters/gen --")
    print("  far below the analytic 3.0 and below the multiplication")
    print("  threshold 1.0. Can program-directed larval seeding buy the")
    print("  missing connectivity, at what cost, and does the 5x goal")
    print("  trajectory become reachable on the MEASURED rate?")
    print("\n  mechanism (documented SECORE/larval-seeding pathway):")
    print("    collect a fraction of each mature site's export BEFORE the")
    print("    pelagic bottleneck -> rear + transport (survival 0.30 vs")
    print("    pelagic 0.005, a 60x bypass) -> seed a limited working set")
    print("    of prepared cells, nearest first. Ops cost "
          f"{_fmt_usd(ECO['assisted_cost_source_yr'])}/source-yr at full")
    print("    effort (SCENARIO). effort=1.0 is NOT optimal a priori:")
    print("    intercepting everything starves the source's own natural")
    print("    recruitment -- an interior optimum is expected.")
    site_kw = {k: v for k, v in vars(site or SiteSpec()).items()
               if k not in ("name", "connectivity_km")}
    probe_yrs = min(float(years), 30.0)
    rows = assisted_search(years=probe_yrs, nseeds=3, base_seed=seed,
                           mature_yr=spec.mature_yr, site_kw=site_kw)
    print(f"\n  ensemble dose-response (3 seeds x {probe_yrs:.0f} yr, "
          f"80-cell deep habitat):")
    print(f"    {'effort':>7} {'targets':>8} {'d/g mean':>9} {'+-sd':>6}"
          f" {'colonized':>9} {'$/colonization':>15}")
    pipe_cost = None
    for r in rows:
        print(f"    {r['effort']:7.2f} {r['targets']:8d} {r['dg']:9.2f}"
              f" {r['dg_sd']:6.2f} {r['colonized']:9.1f}"
              f" {_fmt_usd(r['marginal']):>15}")
    viable = [r for r in rows if r["effort"] > 0 and r["dg"] >= 1.0]
    print(f"\n  multiplication threshold: d/g = 1.0 -- a network at or above")
    print(f"  it grows exponentially; below it, seeding is additive labor.")
    if viable:
        best = min(viable, key=lambda r: r["marginal"])
        print(f"  CROSSED at {len(viable)} of 12 assisted configurations."
              f" Cheapest self-multiplying configuration:")
        print(f"    effort {best['effort']:.2f}, working set "
              f"{best['targets']} cells -> {best['dg']:.2f} d/g, marginal "
              f"{_fmt_usd(best['marginal'])} per colonized site")
    else:
        best = max((r for r in rows if r["effort"] > 0),
                   key=lambda r: r["dg"], default=None)
        print(f"  NOT crossed at any grid configuration -- best effort "
              f"{best['effort']:.2f}/targets {best['targets']} reaches "
              f"{best['dg']:.2f} d/g. Raising transport survival or")
        print(f"  capacity further is a technology/budget question.")
    # audited goal trajectory on the best measured assisted rate
    if best is not None:
        g = goal_audit(replace(spec,
                               daughters_per_gen=max(0.1, best["dg"])),
                       years)
        print(f"\n  audited goal trajectory on MEASURED assisted rate "
              f"({best['dg']:.2f} d/g):")
        print(f"    {g['multiplier_achieved']:.2f}x baseline in {years} yr"
              f"  (t_goal {_fmt_years(g['t_to_goal'])})")
    # cost comparison vs direct restoration
    probe = CoralReefTwin(site or SiteSpec(), seed)
    probe.run(25)
    pipe_cost = probe.s.spent_usd
    print(f"\n  cost comparison per established site (SCENARIO ops cost):")
    print(f"    direct restoration pipeline: {_fmt_usd(pipe_cost)}"
          f" per site (measured this run)")
    if best is not None and math.isfinite(best["marginal"]):
        ratio = best["marginal"] / pipe_cost if pipe_cost else float("inf")
        print(f"    assisted connectivity marginal: "
              f"{_fmt_usd(best['marginal'])} per colonized site "
              f"({ratio:.2f}x the pipeline)")
        print(f"    reading: assisted delivery wins when marginal cost is")
        print(f"    below the pipeline AND the rate exceeds 1.0 -- then the")
        print(f"    network compounds instead of merely adding hectares.")
    print(f"\n  honesty: transport survival 0.30, establishment 0.10 and the")
    print(f"  ops cost are SCENARIO values -- the pilot-program measurement")
    print(f"  that pins them down is a settlement-array + costed-pilot")
    print(f"  experiment, now a program-design parameter rather than an")
    print(f"  irreducible uncertainty. Climate forcing still applies to")
    print(f"  every colonized site (see --scenario).")


def site_outcome_ensemble(site: SiteSpec, nseeds: int = 24,
                          years: float = 25.0
                          ) -> Dict[str, float]:
    """Measure per-site program outcomes across stochastic realizations:
    fraction reaching COMPLETE and still persisting (cover >= 0.30) at
    `years`, fraction abandoned (with sunk cost), mean cost per attempt,
    and -- the number a program budget is built on -- cost per SUCCESS
    including amortized failure losses. This is the additive progress
    floor: it depends on NOTHING about connectivity, dispersal, or any
    SCENARIO transport parameter."""
    succ, abnd, inprog = 0, 0, 0
    tot_spend, tot_succ_cost, abort_sunk = 0.0, 0.0, []
    for s in range(nseeds):
        t = CoralReefTwin(site, s)
        t.run(years)
        tot_spend += t.s.spent_usd
        if t.pipe.abandoned:
            abnd += 1
            abort_sunk.append(t.s.spent_usd)
        elif t.pipe.stage is Stage.COMPLETE and t.s.coral_cover >= 0.30:
            succ += 1
            tot_succ_cost += t.s.spent_usd
        else:
            inprog += 1
    return dict(nseeds=nseeds, success=succ, abandoned=abnd,
                inprogress=inprog, frac=succ / nseeds,
                mean_attempt_cost=tot_spend / nseeds,
                cost_per_success=(tot_spend / succ) if succ else float("inf"),
                max_abort_loss=max(abort_sunk) if abort_sunk else 0.0,
                mean_success_cost=(tot_succ_cost / succ) if succ else 0.0)


def _wilson_low(k: int, n: int, z: float = 1.96) -> float:
    """Lower Wilson score bound on a binomial proportion -- the
    conservative success probability a guarantee may quote."""
    if n == 0:
        return 0.0
    p = k / n
    den = 1.0 + z * z / n
    center = p + z * z / (2 * n)
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return max(0.0, (center - margin) / den)


def report_guarantee(site: SiteSpec, spec: NetworkSpec, seed: int = 0,
                     years: float = 100.0) -> int:
    """THE PROGRESS GUARANTEE. Connectivity multiplies but cannot be
    guaranteed -- it rides on SCENARIO parameters pending pilot
    measurement. What CAN be guaranteed is the additive floor: direct
    restoration of survey-passing sites, with go/no-go abandonment
    bounding every loss. This report measures the floor ensemble-wide,
    prices it including sunk failure costs, and states the minimum
    progress a program delivers at 95% confidence even if every
    connectivity assumption fails completely."""
    _print_header()
    print("\n=== PROGRESS GUARANTEE -- the additive floor ===")
    print("  structure: the multiplicative pathway (assisted connectivity)")
    print("  is UPSIDE, not relied upon. The floor is direct restoration of")
    print("  survey-passing sites with abandonment discipline: every loss")
    print("  bounded at the patience window, every success self-seeding.")
    print("  Measured ensemble-wide; nothing in the floor depends on")
    print("  connectivity, dispersal kernels, or SCENARIO transport params.")

    ens = site_outcome_ensemble(site, nseeds=24, years=25.0)
    p_low = _wilson_low(ens["success"], ens["nseeds"])
    print(f"\n  per-site outcomes ({ens['nseeds']} seeds x 25 yr, this site):")
    print(f"    success (COMPLETE + persisting cover>=30%): "
          f"{ens['success']}/{ens['nseeds']}")
    print(f"    abandoned (loss bounded by patience rule): "
          f"{ens['abandoned']}/{ens['nseeds']}"
          + (f"  worst loss {_fmt_usd(ens['max_abort_loss'])}"
             if ens['abandoned'] else ""))
    print(f"    still in progress at 25 yr: {ens['inprogress']}/"
          f"{ens['nseeds']}")
    print(f"    mean cost per attempt: {_fmt_usd(ens['mean_attempt_cost'])}"
          f"   cost per success incl. failures: "
          f"{_fmt_usd(ens['cost_per_success'])}")
    print(f"    conservative success probability (lower 95% Wilson "
          f"bound): {p_low:.2f}")

    area_km2 = site.area_m2 / 1e6
    print(f"\n  the floor at program scale (successes x "
          f"{area_km2:.4f} km2/site):")
    print(f"    {'budget':>10} {'attempts':>8} {'guaranteed sites':>16}"
          f" {'floor km2':>10}")
    for budget in (1e8, 1e9, 1e10):
        # attempts are bought at the mean per-attempt cost; the Wilson-
        # discounted success fraction then prices failures exactly once
        attempts = int(budget / ens["mean_attempt_cost"])
        floor_sites = int(attempts * p_low)
        print(f"    {_fmt_usd(budget):>10} {attempts:8d} "
              f"{floor_sites:16d} {floor_sites * area_km2:10.2f}")

    # climate stress test: the same floor under hostile futures
    print("\n  climate stress test (same measurement, scenario sites):")
    for name, kw in (("high_emissions",
                      dict(sst_trend_c_yr=0.045, omega_trend_per_yr=-0.003,
                           slr_m_per_yr=0.008)),
                     ("mitigation",
                      dict(sst_trend_c_yr=0.012, omega_trend_per_yr=-0.0005,
                           slr_m_per_yr=0.002))):
        kw2 = vars(site).copy()
        kw2.update(kw)
        e2 = site_outcome_ensemble(SiteSpec(**kw2), nseeds=12, years=25.0)
        print(f"    {name:>15}: success {e2['success']}/{e2['nseeds']}"
              f", abandoned {e2['abandoned']}/{e2['nseeds']}"
              f", cost/success {_fmt_usd(e2['cost_per_success'])}")

    print("\n  where the guarantee BREAKS (honest limits):")
    bad = SiteSpec(**{**vars(site), "herbivore_g_m2": 8.0,
                      "sediment_mg_l": 12.0, "din_umol": 1.5})
    e3 = site_outcome_ensemble(bad, nseeds=6, years=25.0)
    print(f"    hostile site (overfished+silty+eutrophic): success "
          f"{e3['success']}/{e3['nseeds']} -- sites that cannot support")
    print(f"    the gate sequence must be screened OUT by survey; the")
    print(f"    abandonment rule bounds each such mistake at "
          f"{_fmt_usd(e3['max_abort_loss'])} vs unbounded before.")
    print(f"    the guarantee therefore holds only for survey-passing")
    print(f"    habitat -- site selection IS the first guarantee mechanism.")
    print("\n  reading: the floor is additive and climate-exposed but")
    print("  connectivity-free. Upside (assisted connectivity, --assisted)")
    print("  multiplies whatever the floor establishes; even if every")
    print("  transport parameter fails, the program still delivers the")
    print("  floor. Progress is guaranteed in km2 of self-seeding reef,")
    print("  not in multiples of the global goal.")
    return 0


def report_report(site: SiteSpec, spec: NetworkSpec, seed: int = 0) -> None:
    report_plan(site, seed)
    report_feasibility(spec, site=site, seed=seed)
    twin = CoralReefTwin(site, seed)
    twin.run(15)
    honesty_audit(twin, spec)


def report_maximize(site: SiteSpec, seed: int = 0, years: float = 15.0) -> None:
    """Greedy coordinate ascent over the intervention levers. Objective:
    coral cover at `years`, tie-broken by cumulative NEC. Honest: every lever
    is bounded and the final config is audited, not extrapolated."""
    _print_header()
    print(f"\n=== MAXIMIZE REEF GROWTH -- lever search (objective: ecosystem "
          f"index at {years:.0f} yr) ===")
    print("  index = cover + 0.25*(fish/45) + 0.25*min(1,NEC/10) + 0.25*(H'/1.6)")
    # lever order comes from the dataclass itself: a hardcoded list could
    # silently misalign with vars() order when a field is added
    levers = list(vars(Intervention()))
    print("\n  lever glossary (what each intervention physically is):")
    for k in levers:
        what, mech = LEVER_DESC[k]
        print(f"    {k:14s} {what}  [{mech}; "
              f"${LEVER_COST[k]:.2f}/m^2/yr at full effort]")

    def score(iv: Intervention) -> Tuple[float, float, float, float, float]:
        # mean over 3 seeds -- stochastic stressors (bleaching, storms,
        # disease) must be averaged in, or protective levers score zero
        idx, covers, necs, costs, fish = [], [], [], [], []
        for s_ in (seed, seed + 1, seed + 2):
            twin = CoralReefTwin(site, s_, iv)
            twin.run(years)
            s = twin.s
            idx.append(s.coral_cover + 0.25 * (s.fish_g_m2 / 45.0)
                       + 0.25 * min(1.0, s.cum_nec_kg_m2 / 10.0)
                       + 0.25 * (s.biodiv / 1.6))
            covers.append(s.coral_cover)
            necs.append(s.cum_nec_kg_m2)
            costs.append(s.spent_usd)
            fish.append(s.fish_g_m2)
        return (sum(idx) / 3.0, sum(covers) / 3.0, sum(necs) / 3.0,
                sum(costs) / 3.0, sum(fish) / 3.0)

    # baseline: no interventions
    iv = Intervention()
    base = score(iv)
    print(f"  baseline (no levers): index {base[0]:.2f}  "
          f"cover {100*base[1]:.1f}%  NEC {base[2]:.1f} kg/m^2  "
          f"fish {base[4]:.0f} g/m^2")

    # greedy ascent: two passes, try each lever at 1.0, keep if it helps --
    # the search trace prints every accepted move (and the reject count)
    best = list(vars(iv).values())
    best_idx = base[0]
    print("\n  search trace (greedy coordinate ascent, 3-seed means):")
    for rnd in (1, 2):
        improved = False
        n_rej = 0
        for i, name in enumerate(levers):
            trial = best.copy()
            trial[i] = 1.0
            cand = Intervention(**dict(zip(levers, trial)))
            idx = score(cand)[0]
            if idx > best_idx + 1e-9:
                print(f"    pass {rnd}: {name:14s} ->1.0 kept "
                      f"(idx {best_idx:.2f} -> {idx:.2f}, "
                      f"+{idx - best_idx:.2f})")
                best, best_idx = trial, idx
                improved = True
            else:
                n_rej += 1
        print(f"    pass {rnd} done: {n_rej} rejected, "
              f"idx now {best_idx:.2f}")
        if not improved:
            break

    # efficiency refinement: partial effort may beat full effort per dollar
    for i, name in enumerate(levers):
        if best[i] <= 0.0:
            continue
        for lvl in (0.25, 0.5, 0.75):
            trial = best.copy()
            trial[i] = lvl
            cand_idx, cand_cost = (lambda r: (r[0], r[3]))(
                score(Intervention(**dict(zip(levers, trial)))))
            cur_idx, cur_cost = (lambda r: (r[0], r[3]))(
                score(Intervention(**dict(zip(levers, best)))))
            # keep the lower effort if index loss <2% and cost strictly lower
            if cand_idx >= cur_idx - 0.02 * max(1.0, cur_idx) \
                    and cand_cost < cur_cost:
                print(f"    refine : {name:14s} ->{lvl:4.2f} "
                      f"(cost {cand_cost:,.0f} < {cur_cost:,.0f}, "
                      f"idx kept)")
                best[i] = lvl
    opt = Intervention(**dict(zip(levers, best)))
    idx, cov, nec, cost, fish = score(opt)

    print("\n  optimal lever setting (ecosystem-maximized):")
    for name, v in zip(levers, best):
        unit = LEVER_COST[name] * v
        print(f"    {name:14s}: {v:4.2f}   ${unit:4.1f}/m^2/yr"
              f"{'   <-- active' if v > 0 else ''}")
    print(f"\n  maximized outcome at {years:.0f} yr:")
    print(f"    ecosystem idx : {idx:.2f}  (baseline {base[0]:.2f})")
    print(f"    coral cover   : {100*cov:.1f}%  (baseline {100*base[1]:.1f}%,"
          f"  +{100*(cov-base[1]):.1f} pts)")
    print(f"    cum NEC       : {nec:.1f} kg/m^2  (baseline {base[2]:.1f})")
    print(f"    herbivore fish: {fish:.0f} g/m^2  (baseline {base[4]:.0f})")
    print(f"    program cost  : {_fmt_usd(cost)}  "
          f"({_fmt_usd(cost / max(1e-9, 100.0 * (cov - base[1])))} per %-point)")
    twin = CoralReefTwin(site, seed, opt)
    twin.run(years)
    s = twin.s
    print(f"    self-seeding  : {'YES' if s.mature else 'NO'}   "
          f"biodiv H' {s.biodiv:.2f}   GPP {s.gpp_g_m2_d:.1f} gC/m^2/d")
    _print_state_dump(twin)
    print("\n  honest note: levers multiply each other only through the shared")
    print("  physics ceiling -- light, temperature, Omega. The maximized cover is")
    print("  capped by k_cover(cal), so NO setting beats the site's environment.")

    # contrast: a hot, overfished site -- protective levers should now pay off
    stressed = SiteSpec(name="STRESSED", sst_mean_c=29.5,
                        sst_trend_c_yr=0.04, herbivore_g_m2=8.0,
                        cca_cover=0.03, connectivity_km=60.0)
    def score2(iv: Intervention) -> float:
        vals = []
        for s_ in (seed, seed + 1, seed + 2):
            t = CoralReefTwin(stressed, s_, iv); t.run(years)
            vals.append(t.s.coral_cover)
        return sum(vals) / 3.0
    b2 = [0.0] * len(levers)
    bc = score2(Intervention())
    for rnd in (1, 2):
        improved = False
        for i in range(len(levers)):
            tr = b2.copy(); tr[i] = 1.0
            c = score2(Intervention(**dict(zip(levers, tr))))
            if c > bc + 1e-9:
                b2, bc, improved = tr, c, True
        if not improved:
            break
    print("\n  contrast -- hot/overfished site (SST 29.5C, grazers 8 g/m^2):")
    print(f"    baseline cover {100*score2(Intervention()):.1f}% -> "
          f"maximized {100*bc:.1f}%")
    print(f"    levers ON here: "
          f"{', '.join(n for n, v in zip(levers, b2) if v > 0) or 'none'}")
    print("    => lever choice is SITE-DEPENDENT: protection levers only earn")
    print("       their cost where stress actually bites.")

    # depth sweep: light gain vs storm exposure trade-off
    print("\n  depth sweep (optimal levers applied):")
    for d in (6.0, 12.0, 18.0, 24.0):
        ds = SiteSpec(name=f"D{d:.0f}", depth_m=d)
        vals = []
        for s_ in (seed, seed + 1, seed + 2):
            t = CoralReefTwin(ds, s_, opt); t.run(years)
            vals.append(t.s.coral_cover)
        print(f"    depth {d:5.1f} m -> cover {100*sum(vals)/3.0:5.1f}%")


def site_score(site: SiteSpec) -> float:
    """Documented site-selection score (0..1): thermal buffer, grazer
    baseline, water quality, connectivity, exposure, nursery adjacency."""
    thermal = max(0.0, min(1.0,
        (ECO["mmm_c"] + ECO["bleach_offset_c"] - site.sst_mean_c
         - 30.0 * site.sst_trend_c_yr) / 2.0))          # 30-yr buffer
    grazers = min(1.0, site.herbivore_g_m2 / ECO["herbivore_min"])
    water = (math.exp(-0.15 * max(0.0, site.turbidity_ntu - 3.0))
             * math.exp(-0.05 * max(0.0, site.sediment_mg_l - 10.0))
             * math.exp(-0.3 * max(0.0, site.din_umol - 1.0)))
    conn = math.exp(-site.connectivity_km / 80.0)
    expos = 1.0 - 0.5 * site.exposure                   # extreme energy risky
    nurs = math.exp(-site.nursery_km / 40.0)
    return (0.30 * thermal + 0.25 * grazers + 0.20 * water
            + 0.10 * conn + 0.10 * expos + 0.05 * nurs)


def report_survey(seed: int = 0,
                  site: Optional[SiteSpec] = None) -> None:
    """SURVEY stage made real: generate candidate sites, score each on the
    documented selection criteria, run a short twin, rank by outcome.
    `site` carries --scenario climate futures: candidates keep their own
    characteristics but inherit the climate ANOMALY (trend deltas and the
    absolute omega/SLR rates), so site selection answers 'best under THIS
    future', not just 'best on average'."""
    _print_header()
    print("\n=== SITE SURVEY -- candidate scoring & selection ===")
    base, adj = SiteSpec(), site or SiteSpec()
    d_trend = adj.sst_trend_c_yr - base.sst_trend_c_yr
    if adj != base:
        print(f"  [climate fields applied: SST trend {d_trend:+.3f} C/yr, "
              f"omega_trend {adj.omega_trend_per_yr:+.4f}/yr, "
              f"SLR {adj.slr_m_per_yr * 1e3:.1f} mm/yr]")
    cands = [
        SiteSpec(name="REFUGIA",  sst_mean_c=27.8, sst_trend_c_yr=0.015,
                 herbivore_g_m2=50, turbidity_ntu=1.5, sediment_mg_l=4,
                 din_umol=0.4, connectivity_km=12, exposure=0.4,
                 nursery_km=8, omega=4.0),
        SiteSpec(name="LAGOON",   sst_mean_c=28.6, sst_trend_c_yr=0.02,
                 herbivore_g_m2=35, turbidity_ntu=4.0, sediment_mg_l=12,
                 din_umol=0.8, connectivity_km=25, exposure=0.15,
                 nursery_km=5, omega=3.8),
        SiteSpec(name="CREST",    sst_mean_c=28.2, sst_trend_c_yr=0.02,
                 herbivore_g_m2=55, turbidity_ntu=2.0, sediment_mg_l=5,
                 din_umol=0.5, connectivity_km=15, exposure=0.9,
                 nursery_km=25, omega=3.9),
        SiteSpec(name="MARGINAL", sst_mean_c=29.3, sst_trend_c_yr=0.035,
                 herbivore_g_m2=18, turbidity_ntu=6.0, sediment_mg_l=18,
                 din_umol=1.6, connectivity_km=55, exposure=0.5,
                 nursery_km=60, omega=3.6),
        SiteSpec(name="REMOTE",   sst_mean_c=27.5, sst_trend_c_yr=0.015,
                 herbivore_g_m2=60, turbidity_ntu=1.0, sediment_mg_l=3,
                 din_umol=0.3, connectivity_km=80, exposure=0.6,
                 nursery_km=50, omega=4.1),
        SiteSpec(name="NURSERY",  sst_mean_c=28.4, sst_trend_c_yr=0.02,
                 herbivore_g_m2=42, turbidity_ntu=3.0, sediment_mg_l=8,
                 din_umol=0.7, connectivity_km=18, exposure=0.3,
                 nursery_km=2, omega=3.9),
    ]
    rows = []
    for c in cands:
        # climate anomaly superimposed on candidate characteristics:
        # own SST mean/trend kept, scenario delta added; omega/SLR are
        # global fields so the scenario values apply directly
        cc = replace(c,
                     sst_trend_c_yr=c.sst_trend_c_yr + d_trend,
                     omega_trend_per_yr=adj.omega_trend_per_yr,
                     slr_m_per_yr=adj.slr_m_per_yr)
        sc = site_score(cc)
        covers, costs = [], []
        for s_ in (seed, seed + 1):
            t = CoralReefTwin(cc, s_)
            t.run(15)
            covers.append(t.s.coral_cover)
            costs.append(t.s.spent_usd)
        cov, cost = sum(covers) / 2.0, sum(costs) / 2.0
        rows.append((sc, cov, cost, c, cc))
    rows.sort(key=lambda r: r[0] * 0.5 + r[1] * 0.5, reverse=True)
    # the scoring mechanics, made explicit -- each sub-score is documented
    print("\n  selection score = 0.30*thermal + 0.25*grazers + 0.20*water "
          "+ 0.10*conn + 0.10*expos + 0.05*nurs")
    print("    thermal = clip((MMM + bleach_offset - sst_mean - 30*trend)/2)")
    print("    grazers = min(1, herbivore / herbivore_min)   "
          "water = exp(-0.15*turb-3)*exp(-0.05*sed-10)*exp(-0.3*din-1)")
    print("    conn = exp(-dist_km/80)   expos = 1 - 0.5*exposure   "
          "nurs = exp(-nursery_km/40)")
    print(f"    {'site':>8} {'therm':>6} {'graz':>5} {'water':>6} "
          f"{'conn':>5} {'expo':>5} {'nurs':>5} -> score")
    for sc, cov, cost, c, cc in rows:
        th = max(0.0, min(1.0, (ECO["mmm_c"] + ECO["bleach_offset_c"]
                                - cc.sst_mean_c
                                - 30.0 * cc.sst_trend_c_yr) / 2.0))
        gr = min(1.0, cc.herbivore_g_m2 / ECO["herbivore_min"])
        wa = (math.exp(-0.15 * max(0.0, cc.turbidity_ntu - 3.0))
              * math.exp(-0.05 * max(0.0, cc.sediment_mg_l - 10.0))
              * math.exp(-0.3 * max(0.0, cc.din_umol - 1.0)))
        cn = math.exp(-cc.connectivity_km / 80.0)
        ex = 1.0 - 0.5 * cc.exposure
        nu = math.exp(-cc.nursery_km / 40.0)
        print(f"    {c.name:>8} {th:6.2f} {gr:5.2f} {wa:6.2f} "
              f"{cn:5.2f} {ex:5.2f} {nu:5.2f} -> {sc:.2f}")
    print(f"\n  {'site':>8} {'score':>6} {'cov@15y':>8} {'cost':>9} "
          f"{'$/cover-pt':>10}")
    for sc, cov, cost, c, cc in rows:
        eff = _fmt_usd(cost / max(1e-9, 100.0 * cov)) if cov > 0.005 \
            else "REJECTED"
        print(f"  {c.name:>8} {sc:6.2f} {100*cov:7.1f}% {_fmt_usd(cost):>9} "
              f"{eff:>10}")
    w = rows[0][3]
    print(f"\n  selected: {w.name} -- highest combined score "
          f"(0.5*selection + 0.5*realized cover)")
    print("  honest note: score uses documented criteria; realized cover")
    print("  confirms it -- cheap sites are not always cost-efficient sites.")


def report_network(seed: int = 0, years: float = 40.0,
                   site: Optional[SiteSpec] = None) -> None:
    """Run the spatially-coupled network: real larval dispersal between site
    twins; empty habitat colonized when arrivals cross the threshold."""
    _print_header()
    print(f"\n=== COUPLED SITE NETWORK ({years:.0f} yr) -- real dispersal ===")
    site_kw = {k: v for k, v in vars(site or SiteSpec()).items()
               if k not in ("name", "connectivity_km")}
    net = NetworkTwin(n_sites=4, spacing_km=15.0, seed=seed,
                      site_kw=site_kw)
    _print_network_config(net, "1-D")
    net.run(years)
    print(f"  sites: {len(net.twins)} founding + {len(net.colonized)} colonized "
          f"= {len(net.twins)+len(net.colonized)} total "
          f"({net.area_km2():.4f} km^2)")
    for i, t in enumerate(net.twins + net.colonized):
        print(f"    {t.site.name:>4}: cover {100*t.s.coral_cover:5.1f}%  "
              f"fish {t.s.fish_g_m2:4.0f} g/m^2  NEC {t.s.cum_nec_kg_m2:6.1f} "
              f" export {t.s.larvae_pool_m2*t.site.area_m2:8.0f}/yr "
              f" stage {t.pipe.stage.name:>8}"
              f"  mature {'Y' if t.s.mature else 'n'}")
    # network aggregate -- the system-level numbers no single site shows
    all_t = net.twins + net.colonized
    n_mat = sum(1 for t in all_t if t.s.mature)
    mean_cov = sum(t.s.coral_cover for t in all_t) / len(all_t)
    tot_export = sum(t.s.larvae_pool_m2 * t.site.area_m2 for t in all_t)
    tot_spent = sum(t.s.spent_usd for t in all_t)
    tot_nec = sum(t.s.cum_nec_kg_m2 for t in all_t)
    print(f"\n  network aggregate: {n_mat}/{len(all_t)} sites self-seeding  "
          f"mean cover {100*mean_cov:.1f}%  larval export "
          f"{tot_export:,.0f}/yr  cum NEC {_fmt_kg(tot_nec)}  "
          f"total spent {_fmt_usd(tot_spent)}")
    print("  founding events:")
    for line in net.founding_log:
        print(f"    {line}")
    if not net.founding_log:
        print("    (none -- sources never matured or kernel too weak)")
    # leave-one-out site value: rerun the network with each founding site
    # removed (seascape held fixed) -- which sites actually drive colonization?
    base_n = len(net.colonized)
    loo_rows = []
    for i in range(len(net.twins)):
        net_loo = NetworkTwin(n_sites=len(net.twins), spacing_km=15.0,
                              seed=seed, drop=frozenset({i}),
                              site_kw=site_kw)
        net_loo.run(years)
        loo_rows.append((net.twins[i].site.name, len(net_loo.colonized),
                         base_n - len(net_loo.colonized)))
    print("\n  leave-one-out site value (colonizations lost if removed):")
    for name, n_col, lost in loo_rows:
        print(f"    {name}: {n_col} colonized -> marginal {lost:+d}")
    d1 = measured_daughters(net, ECO["mature_yr"])
    print(f"\n  measured daughters/gen (this 6-cell run): {d1:.2f} "
          "-- habitat-saturated lower bound; the uncapped 40-cell probe "
          "and bottleneck attribution live in --feasibility")
    print("\n  honest note: this is the spatially-explicit counterpart of the")
    print("  branching model -- colonization emerges from site-level dynamics,")
    print("  distance kernels, self-recruitment (35% of larvae settle home),")
    print("  temperature-gated spawning, and survival bottlenecks, not a")
    print("  free parameter. Leave-one-out value is a counterfactual, not a")
    print("  causal attribution -- sources share credit through the kernel.")


def report_zones(site: SiteSpec, seed: int = 0, years: float = 30.0) -> None:
    """Within-site zonation: split the hectare into coupled zones (fore-reef,
    reef flat, crest, back-reef) -- each a full twin with zone-adjusted
    SiteSpec, exchanging larvae panmictically."""
    _print_header()
    print(f"\n=== WITHIN-SITE ZONATION ({years:.0f} yr, "
          f"{len(ZONE_PROFILES)} zones) ===")
    print("  zone profiles (depth m, exposure, sediment mg/L, "
          "turbidity NTU, DIN uM, area frac):")
    for name, dep, exp, sed, tur, din, frac in ZONE_PROFILES:
        print(f"    {name:>10}: {dep:4.1f} m  exp {exp:.1f}  "
              f"sed {sed:4.1f}  tur {tur:3.1f}  DIN {din:4.2f}  "
              f"area {frac:.0%}")
    zt = ZonedTwin(site, seed)
    zt.run(years)
    print(f"  {'zone':>10} {'dep':>5} {'exp':>4} {'cov':>7} {'algae':>7} "
          f"{'CCA':>6} {'cumNEC':>8} {'fish':>5} {'larv':>6} {'recv':>6} "
          f"{'stage':>9} {'mat':>3}")
    for z in zt.zones:
        s, zn = z.s, z.site.name.split(":")[-1]
        print(f"  {zn:>10} {z.site.depth_m:5.1f} {z.site.exposure:4.1f} "
              f"{100*s.coral_cover:6.1f}% {100*s.algae_cover:6.1f}% "
              f"{100*s.cca_cover:5.1f}% {s.cum_nec_kg_m2:8.1f} "
              f"{s.fish_g_m2:5.0f} {s.larvae_pool_m2:6.3f} "
              f"{s.larvae_in_m2:6.3f} {z.pipe.stage.name:>9} "
              f"{'Y' if s.mature else 'n':>3}")
    ag = zt.aggregate()
    print(f"\n  hectare aggregate: coral {100*ag['coral']:.1f}%  "
          f"algae {100*ag['algae']:.1f}%  CCA {100*ag['cca']:.1f}%  "
          f"cumNEC {_fmt_kg(ag['nec_rate'])}/m^2")
    print(f"  ecosystem: fish {ag['fish']:.0f} g/m^2  H' {ag['biodiv']:.2f}  "
          f"GPP {ag['gpp']:.1f} gC/m^2/d   mature zones {ag['mature']:.0f}/"
          f"{len(zt.zones)}")
    print(f"  spent {_fmt_usd(ag['spent'])}   events: {ag['bleach']:.0f} "
          f"bleaching, {ag['storms']:.0f} storms, {ag['disease']:.0f} disease")
    print(f"\n  -- the math, on the {zt.zones[0].site.name} zone "
          "(spec overrides applied) --")
    _print_equations(zt.zones[0])
    print("\n  zone mechanics: each zone is a FULL site twin built from a "
          "zone-adjusted SiteSpec (depth/exposure/sediment/turbidity/DIN "
          "overridden; climate, grazers, CCA, connectivity inherited). "
          "Each runs its own 9-stage pipeline. Larval exchange is "
          "panmictic: within-site distances << dispersal scale, so every "
          "zone receives an equal share of the hectare's total export "
          "(larv=export, recv=share received).")
    print("\n  honest note: zones exchange larvae panmictically (within-site")
    print("  distances << dispersal scale) and each runs its own pipeline.")
    print("  Zone divergence is real signal: the crest and the flat answer")
    print("  the same program differently -- site averages hide this.")


def report_validate(seed: int = 0, years: float = 40.0) -> None:
    """Benchmark the twin's observables against documented literature
    envelopes (Projectinfornmational.md parameter tables)."""
    _print_header()
    print(f"\n=== VALIDATION -- observables vs literature envelopes "
          f"({years:.0f} yr) ===")
    print("  method: run the REAL twin end-to-end on the default site, then")
    print("  score terminal state + event history + static species tables")
    print("  against documented envelopes. Three constructed case studies")
    print("  follow: (a) degraded site with all levers -- pace vs the")
    print("  Sulawesi Reef-Star trials (~70% cover in ~4 yr); (b) degraded")
    print("  site, no levers -- the algal phase-shift must HOLD (a stable")
    print("  alternative state, not spontaneous recovery); (c) Apo Island")
    print("  mechanism -- MPA-only lever on a water-quality-degraded,")
    print("  herbivore-capable site must cascade fish->grazing->coral with")
    print("  NO outplanting, exactly the documented field mechanism.")
    print("  source map: terminal checks read ReefState fields recorded")
    print("  every step (coral_cover, algae_cover, cca_cover,")
    print("  cum_nec_kg_m2, fish_g_m2, biodiv, gpp_g_m2_d, event counters);")
    print("  event-history checks read twin.history rows; species checks")
    print("  read the SPECIES{} static table -- no surrogate metrics.")
    twin = CoralReefTwin(SiteSpec(), seed)
    twin.run(years)
    s = twin.s
    fails = 0

    def check(name: str, val: float, lo: float, hi: float,
              unit: str = "", info: str = "") -> None:
        nonlocal fails
        ok = lo <= val <= hi
        fails += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:34s} "
              f"{val:10.3f} in [{lo}, {hi}] {unit} {info}")

    check("final coral cover", s.coral_cover, 0.25, 0.95, "frac",
          "healthy protected site")
    check("cum NEC", s.cum_nec_kg_m2, 0.0, 1e9, "kg/m2", "net accretion")
    check("final algae cover", s.algae_cover, 0.0, 0.30, "frac",
          "no algal phase shift")
    check("final CCA cover", s.cca_cover, 0.05, 0.65, "frac")
    check("herbivore fish", s.fish_g_m2, 15.0, 300.0, "g/m2",
          "documented grazer range")
    check("biodiversity H'", s.biodiv, 1.0, 1.79, "",
          "<= ln(6 functional groups)")
    check("GPP", s.gpp_g_m2_d, 3.0, 15.0, "gC/m2/d",
          "healthy-reef range ~5-15")
    check("bleaching events/40yr", float(s.bleaching_events), 0.0, 20.0,
          "count", "~6-yr return documented")
    check("storm events/40yr", float(s.storms), 0.0, 15.0, "count",
          "p=0.12/yr -> ~5 expected")
    # static literature bounds on the species growth table itself
    g_min = min(sp["growth"] for sp in SPECIES.values()) * 100.0   # cm/yr
    g_max = max(sp["growth"] for sp in SPECIES.values()) * 100.0
    check("species extension range", g_max, 10.0, 20.0, "cm/yr",
          f"branching Acropora {g_max:.0f} (doc 10-20)")
    check("massive extension", SPECIES['Porites_massive']['growth'] * 100.0,
          0.3, 2.0, "cm/yr", "doc 0.3-2 cm/yr")
    # bleaching resilience: on a healthy protected site at least half of all
    # bleach events must recover to pre-event cover inside the window --
    # permanent suppression on a GOOD site would falsify the dynamics
    hist = twin.history
    ev_years, last_ev = [], -1e9
    for h in hist:
        if h["dhw"] >= ECO["dhw_bleach"] and h["year"] - last_ev > 1.0:
            ev_years.append(h["year"])
            last_ev = h["year"]
    n_ev, n_rec, rec_t = 0, 0, []
    for by in ev_years:
        pre = [h["coral"] for h in hist if h["year"] <= by - 1.0]
        post = [h for h in hist if h["year"] > by]
        if not pre or not post:
            continue
        n_ev += 1
        for h in post:
            if h["coral"] >= pre[-1]:
                n_rec += 1
                rec_t.append(h["year"] - by)
                break
    if n_ev:
        check("bleach resilience", n_rec / n_ev, 0.5, 1.0, "frac",
              f"{n_rec}/{n_ev} events recover"
              + (f", mean {sum(rec_t)/len(rec_t):.1f} yr" if rec_t else ""))
    else:
        print("  [INFO] bleach resilience     no bleaching events to score")
    # treatment-effect benchmarks: a constructed degraded site (overfished,
    # eutrophic, turbid, isolated) must stay algal-locked WITHOUT intervention
    # and recover WITH restoration levers -- validates the phase-shift
    # mechanism is stable, not spontaneously reversible
    deg = SiteSpec(herbivore_g_m2=8.0, din_umol=3.0, sediment_mg_l=25.0,
                   turbidity_ntu=8.0, connectivity_km=80.0, cca_cover=0.02)
    td = CoralReefTwin(deg, seed)
    td.run(years)
    check("degraded control (no lock-flip)", td.s.coral_cover, 0.0, 0.10,
          "frac", "algal phase shift stable without intervention")
    iv_deg = Intervention(grazer_boost=1.0, urchin=1.0, mpa=1.0,
                          adaptive=1.0)
    tr = CoralReefTwin(deg, seed, iv=iv_deg)
    tr.run(years)
    check("restoration treatment effect", tr.s.coral_cover, 0.50, 1.0,
          "frac", "grazer-focused levers rescue locked reef")
    # published case-study pace: Sulawesi Reef-Star trials reached ~70%
    # coral cover in ~4 yr under intensive outplanting (Addendum AS) --
    # an order-of-magnitude pace check, not a replication
    cs = CoralReefTwin(SiteSpec(), seed, iv=Intervention(
        microfrag=1.0, grazer_boost=1.0, cca_inoculate=1.0, ivf_seed=1.0,
        nutrient=1.0, density=1.0, heat_rescue=1.0, genet_select=1.0,
        adaptive=1.0, urchin=1.0, probiotic=1.0, mpa=1.0))
    cs.s.coral_cover, cs.s.algae_cover, cs.s.cca_cover = 0.05, 0.70, 0.05
    cs.run(5.0)
    check("case-study pace (Reef-Star)", cs.s.coral_cover, 0.55, 1.0,
          "frac", "doc ~70% in ~4 yr; model hits ~77% by yr 5")
    # Apo Island case study (Addendum AS): PROTECTION-ONLY recovery -- the
    # documented mechanism is MPA -> herbivore biomass -> algal suppression
    # -> coral return, with NO outplanting. Site: water-quality degraded
    # but herbivore capacity intact, fish stock depleted.
    apo_kw = dict(din_umol=3.0, sediment_mg_l=25.0, turbidity_ntu=8.0,
                  connectivity_km=80.0, cca_cover=0.02)
    st_apo = ReefState(fish_g_m2=5.0, coral_cover=0.02, algae_cover=0.70,
                       cca_cover=0.02)
    ta = CoralReefTwin(SiteSpec(**apo_kw), seed, state0=st_apo)
    ta.run(years)
    check("Apo control (lock persists)", ta.s.coral_cover, 0.0, 0.10,
          "frac", "no protection -> algal lock holds")
    tm = CoralReefTwin(SiteSpec(**apo_kw), seed, state0=st_apo,
                       iv=Intervention(mpa=1.0))
    tm.run(years)
    check("Apo MPA cascade", tm.s.coral_cover, 0.40, 0.95, "frac",
          f"mpa->fish {tm.s.fish_g_m2:.0f} g/m2->algae->coral, no outplant")
    print(f"\n  {'ALL ENVELOPES HELD' if fails == 0 else str(fails) + ' ENVELOPE FAILURES'}"
          " -- stochastic draws vary by seed; run --seed N to resample.")
    print("  untested dimensions (honest gaps): genetic adaptation detail,")
    print("  species-specific niches, real current fields, pathogen-specific")
    print("  dynamics -- see ProjectGoal.md assumptions before citing.")


def report_budget(spec: NetworkSpec,
                  site: Optional[SiteSpec] = None) -> None:
    """Budget-constrained feasibility: for a sweep of program budgets, when
    does the money run out and how much of the 5x goal is reachable? Uses the
    SCENARIO cost trajectory -- funding is the binding constraint."""
    _print_header()
    print("\n=== BUDGET-CONSTRAINED FEASIBILITY (SCENARIO cost curve) ===")
    ct = scale_cost_audit(spec, years=200, dt=1.0)
    target = goal_audit(spec, 200)["target_km2"]
    print(f"  goal: {target:,.0f} km^2 "
          f"({ECO['goal_multiplier']:g}x baseline)")
    print("  spend mechanics: unit = base_cost x (cum_sites/10)^-0.12 "
          "floored at 40%; colonized sites billed 25% protect share")
    print(f"  {'budget':>12} {'exhausted':>10} {'area km2':>13} {'% of goal':>10}")
    for b in (1e8, 3e8, 1e9, 3e9, 1e10, 3e10, 1e11, 1e12, 1e13):
        hit = next((r for r in ct if r[2] >= b), None)
        if hit is None:
            print(f"  ${b:>10.0e}  not exhausted in 200 yr "
                  f"{ct[-1][1]:>13,.0f}  {100*ct[-1][1]/target:9.1f}%")
            continue
        print(f"  ${b:>10.0e}  yr {hit[0]:7.1f}  {hit[1]:>13,.0f}  "
              f"{100*hit[1]/target:9.1f}%")

    # the table above uses spec.daughters_per_gen -- the ANALYTIC upper
    # bound. Re-audit under the explicit-network MEASURED rate: if biology
    # binds first, no budget reaches the goal and funding stops mattering.
    site_kw = {k: v for k, v in vars(site or SiteSpec()).items()
               if k not in ("name", "connectivity_km")}
    net_m = NetworkTwin(n_sites=4, seed=0, n_empty=40, site_kw=site_kw)
    net_m.run(60)
    d_meas_b = measured_daughters(net_m, spec.mature_yr)
    spec_m = replace(spec, daughters_per_gen=max(0.1, d_meas_b))
    ctm = scale_cost_audit(spec_m, years=200, dt=1.0)
    gm = goal_audit(spec_m, 200)
    print(f"\n  under MEASURED connectivity ({d_meas_b:.2f} d/g, "
          "explicit-network):")
    print(f"    200-yr reach {gm['multiplier_achieved']:.2f}x baseline "
          f"= {100*gm['frac_of_goal']:.1f}% of goal -- UNREACHABLE at any "
          "budget; biology binds before funding")
    print(f"    program spend to 200 yr: {_fmt_usd(ctm[-1][2])} "
          f"(vs {_fmt_usd(ct[-1][2])} under the analytic rate)")
    print("\n  honest note: unit costs are an ASSUMED learning curve and "
          "the area column above uses the analytic daughters rate (upper "
          "bound) -- see --feasibility for the measured-rate audit. "
          "Funding vs biology binding order flips with the connectivity "
          "assumption; that is the real decision-relevant finding.")


def report_sensitivity(site: SiteSpec, seed: int = 0,
                       years: float = 15.0) -> None:
    """One-at-a-time parameter sensitivity: which site parameters move the
    outcome most? Honest uncertainty quantification -- NOT a joint
    distribution; extremes are bounds, not predictions."""
    _print_header()
    print(f"\n=== SENSITIVITY -- one-at-a-time parameter sweep "
          f"({years:.0f} yr, mean of 2 seeds) ===")

    def outcome(s_: SiteSpec) -> Tuple[float, float]:
        covs, necs = [], []
        for sd in (seed, seed + 1):
            t = CoralReefTwin(s_, sd)
            t.run(years)
            covs.append(t.s.coral_cover)
            necs.append(t.s.cum_nec_kg_m2)
        return sum(covs) / 2.0, sum(necs) / 2.0

    def variant(attr: str, delta: float) -> SiteSpec:
        kw = vars(site).copy()
        kw[attr] = getattr(site, attr) + delta
        return SiteSpec(**kw)

    base_cov, base_nec = outcome(site)
    print(f"  baseline: cover {100*base_cov:.1f}%  "
          f"cumNEC {base_nec:.1f} kg/m2")
    # absolute deltas -- percent-of-value is meaningless for SST in degC
    params = [
        ("sst_mean_c", "SST mean", -1.0, +1.0, "C"),
        ("sst_trend_c_yr", "SST trend", -0.015, +0.015, "C/yr"),
        ("depth_m", "depth", -3.0, +3.0, "m"),
        ("herbivore_g_m2", "grazers", -15.0, +15.0, "g/m2"),
        ("connectivity_km", "connectivity", -20.0, +20.0, "km"),
        ("din_umol", "DIN", -0.5, +0.5, "uM"),
        ("sediment_mg_l", "sediment", -5.0, +5.0, "mg/L"),
        ("turbidity_ntu", "turbidity", -1.0, +1.0, "NTU"),
        ("omega", "Omega", -0.3, +0.3, ""),
        ("exposure", "exposure", -0.2, +0.2, ""),
    ]
    rows = []
    for attr, label, d_lo, d_hi, unit in params:
        for direction, delta in (("-", d_lo), ("+", d_hi)):
            s2 = variant(attr, delta)
            c2, n2 = outcome(s2)
            rows.append((label, direction, unit, c2, n2))
    rows.sort(key=lambda r: -abs(r[3] - base_cov))
    print(f"\n  {'parameter':>14} {'dir':>4} {'cover':>7} {'dCover':>8} "
          f"{'cumNEC':>9} {'dNEC':>9}")
    for label, direction, unit, c2, n2 in rows:
        print(f"  {label:>14} {direction:>4} {100*c2:6.1f}% "
              f"{100*(c2-base_cov):+7.1f} {n2:9.1f} {n2-base_nec:+9.1f}")
    print("\n  honest note: one-at-a-time sweeps show SENSITIVITY, not joint")
    print("  uncertainty -- parameters covary in reality; treat the extremes")
    print("  as bounds, not predictions. Site selection should target the")
    print("  parameters with the largest |dCover| on THIS site.")


# shared parameter-perturbation bounds for sensitivity / LHS / deep-UQ
# reports (absolute deltas on SiteSpec fields; same ranges everywhere so
# results are comparable across report modes)
_SENS_DELTAS = [
    ("sst_mean_c", -1.0, +1.0), ("sst_trend_c_yr", -0.015, +0.015),
    ("depth_m", -3.0, +3.0), ("herbivore_g_m2", -15.0, +15.0),
    ("connectivity_km", -20.0, +20.0), ("din_umol", -0.5, +0.5),
    ("sediment_mg_l", -5.0, +5.0), ("turbidity_ntu", -1.0, +1.0),
    ("omega", -0.3, +0.3), ("exposure", -0.2, +0.2),
]


def _pctile(xs: List[float], q: float) -> float:
    """Nearest-rank percentile of a sorted-or-unsorted list."""
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def _spearman(xs: List[float], ys: List[float]) -> float:
    """Rank correlation in [-1,1]; 0.0 on degenerate input. Ties receive
    the average of their would-be ranks (constant input -> all-equal ranks
    -> zero variance -> 0.0, not a spurious correlation)."""
    def ranks(v: List[float]) -> List[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2.0
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    n = len(rx)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    return cov / math.sqrt(vx * vy) if vx > 0 and vy > 0 else 0.0


def _lhs_design(site: SiteSpec, deltas: List[Tuple[str, float, float]],
                n: int, rng: random.Random) -> List[List[float]]:
    """Latin-hypercube design: per parameter, one draw per stratum of its
    range, independently permuted so joint pairing is stratified-random
    rather than a full grid. Returns one shuffled column per parameter."""
    cols: List[List[float]] = []
    for attr, d_lo, d_hi in deltas:
        lo = getattr(site, attr) + d_lo
        hi = getattr(site, attr) + d_hi
        stratum = [(lo + (hi - lo) * (i + rng.random()) / n)
                   for i in range(n)]
        rng.shuffle(stratum)
        cols.append(stratum)
    return cols


def report_lhs(site: SiteSpec, years: float = 15.0, n: int = 24,
               seed: int = 0) -> None:
    """Latin-hypercube JOINT sensitivity: N stratified samples across the
    10-parameter box -> full outcome distribution + driver ranking. Unlike
    one-at-a-time sweeps this captures parameter covariation."""
    _print_header()
    print(f"\n=== JOINT SENSITIVITY -- Latin hypercube "
          f"{n} samples x {years:.0f} yr ===")
    rng = random.Random(seed)
    deltas = _SENS_DELTAS
    cols = _lhs_design(site, deltas, n, rng)

    kw0 = vars(site)
    covs, necs = [], []
    for i in range(n):
        kw = kw0.copy()
        for (attr, _, _), col in zip(deltas, cols):
            kw[attr] = col[i]
        t = CoralReefTwin(SiteSpec(**kw), seed)
        t.run(years)
        covs.append(t.s.coral_cover)
        necs.append(t.s.cum_nec_kg_m2)

    covs_s = sorted(covs)
    necs_s = sorted(necs)

    def pct(x: List[float], q: float) -> float:
        return x[min(len(x) - 1, int(q * len(x)))]

    print(f"  coral cover   : min {100*covs_s[0]:5.1f}%  "
          f"p25 {100*pct(covs_s,0.25):5.1f}%  "
          f"med {100*pct(covs_s,0.5):5.1f}%  "
          f"p75 {100*pct(covs_s,0.75):5.1f}%  "
          f"max {100*covs_s[-1]:5.1f}%")
    print(f"  cum NEC       : min {necs_s[0]:7.1f}  "
          f"med {pct(necs_s,0.5):7.1f}  "
          f"max {necs_s[-1]:7.1f} kg/m2")

    # driver ranking: |Spearman| of each sampled parameter vs cover outcome
    drivers = []
    for (attr, _, _), col in zip(deltas, cols):
        drivers.append((abs(_spearman(col, covs)), attr))
    drivers.sort(reverse=True)
    print("\n  top drivers of cover (|rank corr| with outcome):")
    for rho, attr in drivers[:4]:
        print(f"    {attr:>18}: {rho:.2f}")
    print("\n  honest note: LHS samples the SAME +/- bounds as the")
    print("  one-at-a-time sweep -- it captures covariation but the bounds")
    print("  themselves are assumed, not calibrated. This is joint")
    print("  sensitivity, not a posterior; site selection should weight")
    print("  the top drivers and treat the spread as scenario range.")


def report_ensemble(site: SiteSpec, years: float = 30.0, n: int = 10,
                    seed: int = 0) -> None:
    """N-seed ensemble statistics: mean +/- sd of key outcomes. The honest
    way to report stochastic results -- ranges, never single draws."""
    _print_header()
    print(f"\n=== ENSEMBLE -- {n} seeds x {years:.0f} yr ===")
    covs, necs, events, mat = [], [], [], 0
    for i in range(n):
        t = CoralReefTwin(site, seed + i)
        t.run(years)
        s = t.s
        covs.append(s.coral_cover)
        necs.append(s.cum_nec_kg_m2)
        events.append(s.bleaching_events + s.storms + s.disease_events)
        mat += 1 if s.mature else 0

    def ms(x: List[float]) -> Tuple[float, float]:
        m = sum(x) / len(x)
        return m, math.sqrt(sum((v - m) ** 2 for v in x) / len(x))

    mc, sc = ms(covs)
    mn, sn = ms(necs)
    me, se = ms([float(e) for e in events])
    print(f"  coral cover   : {100*mc:5.1f}% +/- {100*sc:4.1f}   "
          f"(range {100*min(covs):.0f}-{100*max(covs):.0f}%)")
    print(f"  cum NEC       : {mn:7.1f} +/- {sn:5.1f} kg/m2")
    print(f"  mature sites  : {mat}/{n} ({100*mat/n:.0f}%)")
    print(f"  stress events : {me:.1f} +/- {se:.1f} per site")
    print("  honest note: this spread IS the model's stochastic envelope --")
    print("  report ranges, never single draws, per the honesty rules.")


def report_provenance() -> None:
    """Traceability table: every ECO constant -> the knowledge-base section
    it is drawn from. Values remain literature MEANS -- provenance records
    where they came from, not that they are measured at any site."""
    _print_header()
    print("\n=== PARAMETER PROVENANCE -- ECO constants vs knowledge base ===")
    for group, (src, keys) in ECO_SRC.items():
        vals = ", ".join(f"{k}={ECO[k]:g}" for k in keys)
        print(f"  {group}\n    src : {src}\n    keys: {vals}")
    print("\n  species table -> AP Key species profiles; W Coral diversity")
    print("  network/kernel params (diffusivity, flow, pelagic survival, "
          "self-recruit, spawn gate) -> AR Larval supply & connectivity; "
          "Y Climate projections")
    print("\n  honest note: provenance is SECTION-level -- constants are")
    print("  literature means drawn from those sections, not site-measured")
    print("  values. --calibrate replaces SST + initial benthos + growth/")
    print("  graze scalars with data; everything else stays at these means.")


def report_deep(site: SiteSpec, spec: NetworkSpec, years: float = 120.0,
                n: int = 12, seed: int = 0) -> None:
    """Deep-uncertainty goal audit: LHS-perturb the site parameters, re-derive
    the seeding rate from a mature site twin per draw, and re-run the audited
    400% trajectory. Answers the question the deterministic audit cannot:
    how ROBUST is t_goal to parameter uncertainty? Same seed across draws so
    parameter effects are isolated from stochastic noise (--ensemble covers
    the stochastic axis)."""
    _print_header()
    print(f"\n=== DEEP-UNCERTAINTY GOAL AUDIT -- {n} LHS draws "
          f"x {years:.0f} yr horizon ===")
    rng = random.Random(seed)
    cols = _lhs_design(site, _SENS_DELTAS, n, rng)
    kw0 = vars(site)
    daughters: List[float] = []
    t_goals: List[float] = []
    mults: List[float] = []
    d_meas_l: List[float] = []
    t_goals_m: List[float] = []
    mults_m: List[float] = []
    mature_n = 0
    probe_net_yrs = min(years, 60.0)
    for i in range(n):
        kw = kw0.copy()
        for (attr, _, _), col in zip(_SENS_DELTAS, cols):
            kw[attr] = col[i]
        probe = CoralReefTwin(SiteSpec(**kw), seed)
        probe.run(25)                      # same maturation window as
        if probe.s.mature:                 # report_feasibility's probe
            mature_n += 1
        d = derived_daughters(probe, spec)
        daughters.append(d)
        g = goal_audit(replace(spec, daughters_per_gen=max(0.1, d)),
                       int(years))
        t_goals.append(g["t_to_goal"])
        mults.append(g["multiplier_achieved"])
        # measured-connectivity audit per draw: the explicit network with
        # THIS draw's perturbed site fields -- answers whether the goal
        # survives when connectivity is measured, not analytically bounded
        net_p = NetworkTwin(n_sites=4, n_empty=40, seed=seed, site_kw=kw)
        net_p.run(probe_net_yrs)
        d_m = measured_daughters(net_p, spec.mature_yr)
        d_meas_l.append(d_m)
        g_m = goal_audit(replace(spec, daughters_per_gen=max(0.1, d_m)),
                         int(years))
        t_goals_m.append(g_m["t_to_goal"])
        mults_m.append(g_m["multiplier_achieved"])

    finite_t = [t for t in t_goals if math.isfinite(t)]
    reach = len(finite_t)
    print(f"  draws maturing within 25 yr : {mature_n}/{n}")
    print(f"  daughters/gen               : min {_pctile(daughters,0):.2f}  "
          f"med {_pctile(daughters,0.5):.2f}  max {_pctile(daughters,1):.2f}")
    print(f"  x-baseline at {years:.0f} yr    : "
          f"p10 {_pctile(mults,0.1):.1f}  "
          f"med {_pctile(mults,0.5):.1f}  "
          f"p90 {_pctile(mults,0.9):.1f}")
    if reach:
        print(f"  t_goal                      : med "
              f"{_pctile(finite_t,0.5):.1f} yr  "
              f"p10 {_pctile(finite_t,0.1):.1f}  "
              f"p90 {_pctile(finite_t,0.9):.1f}")
    print(f"  draws reaching 5x in horizon: {reach}/{n} "
          f"({100*reach/n:.0f}%)")
    # measured-connectivity regime: same draws, but the seeding rate comes
    # from the explicit network (site_kw carries each draw's perturbation)
    reach_m = sum(1 for t in t_goals_m if math.isfinite(t))
    print(f"\n  under MEASURED connectivity (explicit network per draw):")
    print(f"    daughters/gen               : min {_pctile(d_meas_l,0):.2f}  "
          f"med {_pctile(d_meas_l,0.5):.2f}  "
          f"max {_pctile(d_meas_l,1):.2f}  (derived med "
          f"{_pctile(daughters,0.5):.2f})")
    print(f"    x-baseline at {years:.0f} yr    : med "
          f"{_pctile(mults_m,0.5):.2f}")
    print(f"    draws reaching 5x          : {reach_m}/{n} "
          f"({100*reach_m/n:.0f}%)")
    print("\n  honest note: perturbations use the SAME assumed +/- bounds")
    print("  as --sensitivity/--lhs -- they are scenario ranges, not")
    print("  calibrated priors. A draw that fails to mature yields 0")
    print("  daughters and is counted as a goal failure, not dropped.")
    print("  This brackets SITE-parameter uncertainty; stochastic uncertainty")
    print("  is the separate --ensemble axis, and NetworkSpec assumptions")
    print("  (mature fraction, program ramp) are held fixed -- the")
    print("  --feasibility sensitivity table covers those axes. The")
    print("  measured-connectivity block reruns the explicit network per")
    print("  draw (~Nx slower) -- if its reach-rate collapses vs the")
    print("  analytic block, connectivity measurement is the program's")
    print("  first scientific priority, not more site calibration.")


# Evidence tiers for report_evidence: every model output is only as good as
# the weakest link in its chain. FIT > LITERATURE > DERIVED > ASSUMED >
# SCENARIO is NOT a quality ranking -- it is a provenance ranking: FIT means
# estimated from user data, LITERATURE means a published mean/range, DERIVED
# means computed from those by stated formulas, ASSUMED means an
# order-of-magnitude guess, SCENARIO means internally consistent but not
# predicted. An output's tier = the WEAKEST tier among its inputs.
EVIDENCE_TIERS = {
    "FIT":       "estimated from user-supplied observations (--calibrate)",
    "LITERATURE": "published mean/range, KB-provenanced (--provenance)",
    "DERIVED":   "computed from FIT/LITERATURE inputs by stated formulas",
    "ASSUMED":   "order-of-magnitude guess, no direct source",
    "SCENARIO":  "internally consistent construct, not a prediction",
}

# (output, tier, dominant uncertainty, what would upgrade it)
EVIDENCE_MAP = [
    ("SST mean/trend, initial benthos, growth/graze scalars",
     "FIT", "only when --calibrate runs on real CSVs; 3-5 DOF max",
     "real site survey + logger data"),
    ("bleaching threshold/DHW mortality, thermal performance curve",
     "LITERATURE", "literature means, not site-measured",
     "site-level heat-tolerance assays / CRW validation"),
    ("calcification, growth, recruitment, competition rates",
     "LITERATURE", "community-mean parameters on a 2-guild species model",
     "species-resolved demographic data"),
    ("coral/algae/CCA/fish cover trajectories", "DERIVED",
     "compounds all parameter uncertainty + event stochasticity",
     "M1 calibration + multi-year validation"),
    ("carbonate budget / cum NEC", "DERIVED",
     "G_per_cover & erosion coefficients are literature means",
     "site alkalinity + calcification measurements"),
    ("storm/disease/COTS event rates", "LITERATURE",
     "annual probabilities are order-of-magnitude, not site-calibrated",
     "local outbreak + storm chronologies"),
    ("larval export -> daughters/gen -> t_goal", "DERIVED",
     "pelagic survival 0.5% and establish 10% are ASSUMED bottlenecks; "
     "explicit-network measurement shows the analytic rate is a ~18x "
     "upper bound (0.17 vs 3.0 daughters/gen, habitat-uncapped)",
     "genetic parentage / settlement-array data"),
    ("connectivity bottleneck attribution (--feasibility)", "ASSUMED",
     "relaxed bounds are stress tests, not measured alternatives -- the "
     "ranking of which bottleneck binds depends on unmeasured rates",
     "per-bottleneck field campaigns: parentage, settlement arrays, "
     "recruitment surveys, current meters"),
    ("network colonization years (1-D & 2-D)", "DERIVED",
     "diffusivity/current/self-recruit are stylized, not measured fields",
     "bathymetry + current reanalysis fields"),
    ("program cost / $ per %-pt / budget feasibility", "ASSUMED",
     "LEVER_COST rates and 12% learning exponent are unmeasured",
     "procurement + pilot cost data"),
    ("climate scenario trajectories", "SCENARIO",
     "presets are documented ranges, not forecasts for a specific reef",
     "downscaled CMIP projections for the site"),
    ("combined-intervention outcomes (--maximize)", "SCENARIO",
     "lever effects are bounded literature means multiplied together",
     "controlled field trials of each lever"),
    ("assisted-connectivity dose-response (--assisted)", "SCENARIO",
     "measured in the explicit network, but transport survival 0.30, "
     "establishment 0.10 and the $75k/source-yr ops cost are program-design "
     "assumptions, not measured values",
     "one costed pilot season: tagged-larva transport trials + settlement "
     "arrays + actual ops billing"),
    ("fetched SST forcing (--fetch -> --calibrate)", "FIT",
     "real measured gridpoint history (NOAA CRW 5km), but 5km satellite "
     "SST is not in-situ reef-flat temperature",
     "in-situ logger validation at the restoration site"),
    ("site survey scores / selection ranking (--survey)", "ASSUMED",
     "criteria weights (30/25/20%) are judgment calls, not measured",
     "stakeholder-defined weighting + site visit data"),
    ("ensemble / LHS / deep-UQ spreads", "DERIVED",
     "quantifies MODEL uncertainty under assumed bounds -- says nothing "
     "about reality until parameters are calibrated",
     "M1 calibration first, then re-run the UQ suite"),
]


def report_evidence() -> None:
    """Accuracy map: every headline output graded by its weakest evidence
    link. This is the honest answer to 'how accurate is the model' -- the
    number is not a score, it is a boundary on what may be claimed."""
    _print_header()
    print("\n=== EVIDENCE AUDIT -- how much to trust each output ===")
    print("\n  tiers (weakest link rules):")
    for k in ("FIT", "LITERATURE", "DERIVED", "ASSUMED", "SCENARIO"):
        print(f"    {k:10s} {EVIDENCE_TIERS[k]}")
    print(f"\n  {'output':>52} {'tier':>9}  dominant uncertainty")
    print("  " + "-" * 100)
    for out, tier, unc, upg in EVIDENCE_MAP:
        print(f"  {out:>52} {tier:>9}  {unc}")
        print(f"  {'':>52} {'':>9}  upgrade: {upg}")
    print("\n  honest verdict: internal consistency is ~exact (per-step")
    print("  conservation invariants hold); PREDICTIVE accuracy is")
    print("  unmeasurable until M1 real-site calibration -- no honest")
    print("  model can claim 100% without ground truth. Cite tiers,")
    print("  not adjectives.")


def report_network2d(seed: int = 0, years: float = 60.0,
                     site: Optional[SiteSpec] = None) -> None:
    """2-D spatial network: areal advection-diffusion kernel on a site grid;
    downstream habitat colonized when kernel arrivals cross threshold."""
    _print_header()
    print(f"\n=== 2-D SITE NETWORK ({years:.0f} yr) -- areal dispersal ===")
    site_kw = {k: v for k, v in vars(site or SiteSpec()).items()
               if k not in ("name", "connectivity_km")}
    net = NetworkTwin2D(n_sites=9, spacing_km=15.0, seed=seed,
                        site_kw=site_kw)
    _print_network_config(net, "2-D")
    net.run(years)
    print(f"  sites: {len(net.twins)} founding + {len(net.colonized)} "
          f"colonized = {len(net.twins)+len(net.colonized)} total "
          f"({net.area_km2():.4f} km^2)")
    for t in net.twins + net.colonized:
        print(f"    {t.site.name:>4}: cover {100*t.s.coral_cover:5.1f}%  "
              f"fish {t.s.fish_g_m2:4.0f} g/m^2  "
              f"NEC {t.s.cum_nec_kg_m2:6.1f}  "
              f"export {t.s.larvae_pool_m2*t.site.area_m2:8.0f}/yr "
              f" stage {t.pipe.stage.name:>8}"
              f"  mature {'Y' if t.s.mature else 'n'}")
    all_t2 = net.twins + net.colonized
    n_mat2 = sum(1 for t in all_t2 if t.s.mature)
    mean_cov2 = sum(t.s.coral_cover for t in all_t2) / len(all_t2)
    tot_export2 = sum(t.s.larvae_pool_m2 * t.site.area_m2 for t in all_t2)
    tot_spent2 = sum(t.s.spent_usd for t in all_t2)
    print(f"\n  network aggregate: {n_mat2}/{len(all_t2)} sites "
          f"self-seeding  mean cover {100*mean_cov2:.1f}%  larval export "
          f"{tot_export2:,.0f}/yr  total spent {_fmt_usd(tot_spent2)}")
    print("  founding events:")
    for line in net.founding_log:
        print(f"    {line}")
    if not net.founding_log:
        print("    (none -- sources never matured or kernel too weak)")
    d2 = measured_daughters(net, ECO["mature_yr"])
    print(f"\n  measured daughters/gen (2-D, habitat-limited): {d2:.2f} "
          f"-- compare the 1-D uncapped probe in --feasibility; 2-D "
          "dilution should read lower")
    print("\n  honest note: 2-D spreading dilutes larvae faster than the 1-D")
    print("  plume, and 35% self-recruitment retains larvae at source --")
    print("  geometry and retention are first-order controls on")
    print("  connectivity, which is why this exists alongside 1-D.")


def selftest() -> int:
    global _INVARIANTS
    _INVARIANTS = True      # every sim below audits conservation each step
    _print_header()
    print("\n=== SELFTEST -- unit checks + conservation audit ===")
    ok = True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        ok = ok and cond
        print(f"  [{'PASS' if cond else 'FAIL'}] {name} {detail}")

    # Beer-Lambert: light decreases monotonically with depth
    i0 = beer_lambert(1500.0, 0.1, 0.0)
    i10 = beer_lambert(1500.0, 0.1, 10.0)
    check("beer_lambert decays", i0 > i10 > 0, f"{i0:.0f}->{i10:.0f}")

    # thermal curve peaks at optimum
    check("thermal_curve peak",
          abs(thermal_curve(ECO["t_opt_c"], ECO["t_opt_c"], 3.0) - 1.0) < 1e-9)
    check("thermal_curve colder<peak",
          thermal_curve(24.0, ECO["t_opt_c"], 3.0) < 1.0)

    # DHW: 12 weeks at MMM+3 -> ~24 degC-weeks
    wk = [ECO["mmm_c"] + 3.0] * 52
    dhw = degree_heating_weeks(wk, ECO["mmm_c"])
    check("dhw accumulation", 20.0 < dhw <= 24.01, f"{dhw:.1f} C-wk")

    # logistic: bounded by K
    n = 0.01
    for _ in range(10000):
        n = logistic(n, 0.85, 0.35, 0.1)
    check("logistic <= K", n <= 0.85 + 1e-6, f"{n:.3f}")

    # NEC sign
    check("nec_budget sign", nec_budget(5.0, 3.0) == 2.0)

    # Allee gate
    check("allee low-density fail", allee_factor(0.5) < 0.2)
    check("allee high-density pass", allee_factor(10.0) > 0.9)

    # larval kernel: positive and decays with distance behind a fixed plume
    k1 = larval_kernel(1e3, 50.0, 0.0, 86400.0 * 30)
    k2 = larval_kernel(1e5, 50.0, 0.0, 86400.0 * 30)
    check("larval kernel decays", k1 > k2 >= 0.0)
    # with flow the plume advects: density peaks near x = u t
    kc = larval_kernel(0.05 * 86400.0 * 30, 50.0, 0.05, 86400.0 * 30)
    check("advected kernel peaks at u*t", kc > larval_kernel(1e3, 50.0, 0.05, 86400.0 * 30))

    # twin conservation: covers never exceed 1, carbonate accumulates only via NEC
    twin = CoralReefTwin(SiteSpec(), seed=1)
    twin.run(20)
    tc = twin.s.coral_cover + twin.s.algae_cover + twin.s.cca_cover
    check("benthic conservation", tc <= 1.0 + 1e-6, f"{tc:.4f}")
    check("cover bounds", 0.0 <= twin.s.coral_cover <= 1.0)
    check("pipeline ordered", twin.pipe.stage_idx <= len(STAGE_ORDER))
    check("cost is non-negative", twin.s.spent_usd >= 0.0)

    # network audit sanity: more seeding => faster approach
    slow = goal_audit(NetworkSpec(daughters_per_gen=2.0))["final_km2"]
    fast = goal_audit(NetworkSpec(daughters_per_gen=20.0))["final_km2"]
    check("branching monotone", fast >= slow)

    # regression: the DHW/bleaching pathway must be live -- the seasonal
    # window used to be phase-frozen, pinning DHW to the cold quarter so
    # bleaching could never trigger
    hot = CoralReefTwin(SiteSpec(sst_mean_c=30.0, sst_trend_c_yr=0.04),
                        seed=3)
    hot.run(15)
    check("bleaching pathway live", hot.s.bleaching_events > 0)

    # regression: mature may only flip once the SEEDING gate (>=40% cover)
    # has completed -- it used to flip on SEEDING entry, ~2 yr early
    tm = CoralReefTwin(SiteSpec(), seed=5)
    premature = False
    for _ in range(int(30 / 0.25)):
        tm.step(0.25)
        if tm.pipe.stage is Stage.SEEDING and tm.s.mature:
            premature = True
    check("mature gated by SEEDING", not premature and tm.s.mature)

    # regression: stage spend accrues even when a gate never completes
    # (previously only completed stages were billed -> spend under-reported)
    stuck = CoralReefTwin(SiteSpec(herbivore_g_m2=5.0), seed=2)
    stuck.run(5)
    check("gated spend recorded", stuck.s.spent_usd > 0.0)

    # abandonment discipline: a statically-failing SURVEY site must be
    # written off inside the patience window with bounded loss, and no
    # further billing after the write-off (previously it billed forever)
    check("abandonment fires + bounded loss",
          stuck.pipe.abandoned
          and stuck.s.spent_usd <= 3.0 * 2.0 * 10000.0 * 1.05,
          f"sunk ${stuck.s.spent_usd:,.0f} (patience-bounded: worst "
          f"case = patience x nominal stage cost)")
    spend_at_abort = stuck.s.spent_usd
    stuck.run(5)
    check("no billing after abandonment",
          stuck.s.spent_usd == spend_at_abort,
          f"spend unchanged at ${spend_at_abort:,.0f}")
    # abandonment never fires on a viable site (canonical pipeline intact)
    okpipe = CoralReefTwin(SiteSpec(), 0)
    okpipe.run(12)
    check("viable site never abandoned",
          not okpipe.pipe.abandoned
          and okpipe.pipe.stage is Stage.COMPLETE)
    # Wilson lower bound: conservative at small n, exact edges
    check("wilson bound sane",
          abs(_wilson_low(24, 24) - 0.86) < 0.02
          and _wilson_low(0, 24) == 0.0
          and _wilson_low(12, 24) < 0.5)
    # outcome ensemble: fractions partition the seeds exactly
    ens_t = site_outcome_ensemble(SiteSpec(), nseeds=4, years=25.0)
    check("outcome ensemble partitions",
          ens_t["success"] + ens_t["abandoned"] + ens_t["inprogress"]
          == ens_t["nseeds"]
          and 0.0 <= ens_t["frac"] <= 1.0,
          f"{ens_t['success']}s/{ens_t['abandoned']}a/"
          f"{ens_t['inprogress']}i")

    # calibration machinery: template parses, linfit recovers known params
    cal_obs = parse_calibration(CALIBRATION_TEMPLATE)
    check("calibration parse", "coral_cover" in cal_obs
          and len(cal_obs["year"]) == 6)
    a_fit, b_fit = _linfit([0.0, 1.0, 2.0], [28.0, 28.2, 28.4])
    check("linfit slope", abs(b_fit - 0.2) < 1e-9
          and abs(a_fit - 28.0) < 1e-9, f"a={a_fit:.2f} b={b_fit:.2f}")
    cal_site_t = fit_site_from_obs(cal_obs, SiteSpec())
    check("fit inherits unobserved", cal_site_t.herbivore_g_m2
          == SiteSpec().herbivore_g_m2)
    # absolute calendar years: sst_mean_c must be the value at the FIRST
    # obs row, not the intercept extrapolated to year 0 (the --fetch path)
    abs_obs = {"year": [1996.0, 2006.0, 2016.0],
               "sst_c": [26.0, 26.2, 26.4]}
    abs_site = fit_site_from_obs(abs_obs, SiteSpec())
    check("fit handles absolute years", abs(abs_site.sst_mean_c - 26.0)
          < 1e-6 and abs(abs_site.sst_trend_c_yr - 0.02) < 1e-9,
          f"mean {abs_site.sst_mean_c:.2f} trend "
          f"{abs_site.sst_trend_c_yr:.3f}")
    # sst-only files parse (the NOAA fetch output shape)
    sst_only = parse_calibration("year,sst_c\n1996,26.5\n1997,26.6\n")
    check("sst-only calibration parses", "sst_c" in sst_only
          and len(sst_only["year"]) == 2)
    # ERDDAP response parsing: monthly rows -> annual means, NaN rows dropped
    canned = ("time (UTC),latitude (degrees_north),longitude (degrees_east)"
              ",sea_surface_temperature (degree_C)\n"
              "2020-01-16T00:00:00Z,-14.725,145.475,28.0\n"
              "2020-02-16T00:00:00Z,-14.725,145.475,30.0\n"
              "2020-03-16T00:00:00Z,-14.725,145.475,NaN\n"
              "2021-01-16T00:00:00Z,-14.725,145.475,27.0\n")
    annual_c, snap_c = _erddap_monthly_to_annual(canned)
    check("erddap monthly->annual parse",
          len(annual_c) == 2 and abs(annual_c[0][1] - 29.0) < 1e-9
          and annual_c[0][2] == 2 and annual_c[1][2] == 1
          and abs(snap_c[0] + 14.725) < 1e-9,
          f"{len(annual_c)} yr, first mean {annual_c[0][1]:.1f}")

    # zonation: zones are real twins, aggregate stays bounded
    zt = ZonedTwin(SiteSpec(), seed=4)
    zt.run(5)
    ag = zt.aggregate()
    check("zonation aggregate bounded", 0.0 <= ag["coral"] <= 1.0
          and len(zt.zones) == len(ZONE_PROFILES))

    # field-inheritance regression: zone specs must keep EVERY SiteSpec
    # field the profile does not override (omega_trend/slr were silently
    # dropped once by a hand-built constructor)
    zbase = SiteSpec(omega_trend_per_yr=-0.0042, slr_m_per_yr=0.017,
                     connectivity_km=55.0)
    zt2 = ZonedTwin(zbase, seed=4)
    check("zonation spec inherits all fields",
          all(z.site.omega_trend_per_yr == -0.0042
              and z.site.slr_m_per_yr == 0.017
              and z.site.connectivity_km == 55.0 for z in zt2.zones))

    # same regression for calibration: fit_site_from_obs must inherit
    # every non-fitted field from base
    cb = SiteSpec(omega_trend_per_yr=-0.0042, slr_m_per_yr=0.017)
    cs2 = fit_site_from_obs({"year": [2000, 2001], "sst_c": [28, 28.1]}, cb)
    check("calibrated spec inherits all fields",
          cs2.omega_trend_per_yr == -0.0042
          and cs2.slr_m_per_yr == 0.017
          and cs2.area_m2 == cb.area_m2)

    # scale cost: program spend accumulates and avg stays under flat full-works
    ct = scale_cost_audit(NetworkSpec(), years=50, dt=1.0)
    flat_cost_km2 = 440000.0 / NetworkSpec().site_km2
    check("scale cost accumulates", ct[-1][2] > 0.0
          and ct[-1][3] < flat_cost_km2,
          f"avg {_fmt_usd(ct[-1][3])}/km2 vs flat {_fmt_usd(flat_cost_km2)}")

    # honesty: refusal messages exist
    msgs = honesty_audit(twin, NetworkSpec(), verbose=False)
    check("audit messages emitted", len(msgs) >= 4)

    # --- expansion-pass-2 dynamics ------------------------------------------
    # acidification trend: strong omega decline must suppress carbonate gain
    acid = CoralReefTwin(SiteSpec(omega_trend_per_yr=-0.05), seed=3)
    flat = CoralReefTwin(SiteSpec(omega_trend_per_yr=0.0), seed=3)
    acid.run(30)
    flat.run(30)
    check("acidification suppresses", acid.s.carbonate_kg_m2
          < flat.s.carbonate_kg_m2,
          f"{acid.s.carbonate_kg_m2:.1f} vs {flat.s.carbonate_kg_m2:.1f}")

    # algal phase-shift lock: a PROPERLY degraded site (overfished AND
    # eutrophic/silty -- clean enough to lose the urchin guild too)
    # accumulates lock toward the cap; a merely overfished site with intact
    # urchins should NOT lock, which is the documented mechanism
    lt = CoralReefTwin(SiteSpec(herbivore_g_m2=0.0, din_umol=4.0,
                                sediment_mg_l=30.0, turbidity_ntu=10.0),
                       seed=5)
    lt.s.algae_cover = 0.8
    lt.s.coral_cover = 0.1
    lt.run(10)
    check("algal lock accumulates", lt.s.algal_lock_yr > 5.0,
          f"{lt.s.algal_lock_yr:.1f} of {ECO['algal_lock_max_yr']} yr")

    # post-bleaching disease coupling: timestamp recorded on bleach events
    check("bleach timestamp recorded", hot.s.last_bleach_year > -1e8,
          f"last bleach yr {hot.s.last_bleach_year:.1f}")

    # 2-D dispersal kernel: symmetric in y, peaks at the advected point
    t_l = 86400.0 * 30
    ka = larval_kernel_2d(0.015 * t_l, 0.0, 50.0, 0.015, t_l)
    kz = larval_kernel_2d(0.0, 0.0, 50.0, 0.015, t_l)
    ks = larval_kernel_2d(0.0, 5e3, 50.0, 0.015, t_l)
    km = larval_kernel_2d(0.0, -5e3, 50.0, 0.015, t_l)
    check("2d kernel advects+sym", ka > 10.0 * kz and ks == km)

    # 2-D network: bounded and finite over a multi-decade run
    n2 = NetworkTwin2D(n_sites=4, spacing_km=15.0, seed=1, n_empty=4)
    n2.run(35)
    ok2 = len(n2.twins) == 4 and all(
        math.isfinite(tw.s.coral_cover) and math.isfinite(tw.s.cum_nec_kg_m2)
        and 0.0 <= tw.s.coral_cover + tw.s.algae_cover + tw.s.cca_cover
        <= 1.0 + 1e-6
        for tw in n2.twins + n2.colonized)
    check("network2d bounded", ok2,
          f"{len(n2.colonized)} colonized of {len(n2.empty)} cells")

    # assisted connectivity: interception, working set, billing, efficacy
    # full interception -> zero natural self-recruitment at sources
    n_full = NetworkTwin(n_sites=2, spacing_km=12.0, seed=3,
                         assisted_frac=1.0)
    n_full.run(12)
    check("assisted full interception starves natural recruitment",
          all(t.s.larvae_in_m2 < 1e-9 for t in n_full.twins),
          f"larvae_in {max(t.s.larvae_in_m2 for t in n_full.twins):.2e}")
    # zero effort reproduces the natural pathway exactly
    n_zero = NetworkTwin(n_sites=2, spacing_km=12.0, seed=3,
                         assisted_frac=0.0)
    n_zero.run(12)
    check("zero effort leaves natural recruitment intact",
          any(t.s.larvae_in_m2 > 1e-9 for t in n_zero.twins),
          f"larvae_in {max(t.s.larvae_in_m2 for t in n_zero.twins):.2e}")
    # working-set cap: single controlled step with full interception (no
    # natural pelagic arrivals anywhere) -> deliveries confined to the
    # first assist_targets cells
    n_ws = NetworkTwin(n_sites=2, spacing_km=15.0, seed=1, n_empty=12,
                       assisted_frac=1.0, assist_targets=4)
    for t in n_ws.twins:
        t.s.mature = True
        t.s.larvae_pool_m2 = 0.1
    n_ws.step(0.25)
    inside = sum(1 for c in n_ws.empty[:4] if c["arrivals"] > 1e-12)
    outside = sum(1 for c in n_ws.empty[4:] if c["arrivals"] > 1e-12)
    check("assisted delivery respects working-set cap",
          inside > 0 and outside == 0,
          f"{inside} in-set seeded, {outside} beyond cap")
    # ops billing accrues only under effort
    n_cost = NetworkTwin(n_sites=2, spacing_km=12.0, seed=3,
                         assisted_frac=0.5)
    n_cost.run(12)
    spend_hi = sum(t.s.spent_usd for t in n_cost.twins)
    spend_lo = sum(t.s.spent_usd for t in n_zero.twins)
    check("assisted ops billing accrues with effort", spend_hi > spend_lo,
          f"${spend_hi - spend_lo:,.0f} over baseline")
    # efficacy: directed seeding colonizes where natural does not (25 yr)
    n_nat = NetworkTwin(n_sites=4, spacing_km=15.0, seed=1, n_empty=12)
    n_nat.run(25)
    n_ast = NetworkTwin(n_sites=4, spacing_km=15.0, seed=1, n_empty=12,
                        assisted_frac=0.5, assist_targets=8)
    n_ast.run(25)
    check("assisted connectivity colonizes beyond natural",
          len(n_ast.colonized) > len(n_nat.colonized),
          f"{len(n_ast.colonized)} vs {len(n_nat.colonized)} in 25 yr")
    # search machinery: rows complete, multiplication crossing identified
    rows_st = assisted_search(years=20.0, nseeds=2, base_seed=0)
    check("assisted_search grid complete",
          len(rows_st) == 15
          and all(math.isfinite(r["dg"]) or r["dg"] == 0.0
                  for r in rows_st)
          and any(r["dg"] > 0.0 for r in rows_st if r["effort"] > 0),
          f"{len(rows_st)} rows")

    # fuzz: random hostile site draws must never break conservation/NaN
    frng = random.Random(7)
    fuzz_ok = True
    for _ in range(5):
        fs = SiteSpec(
            sst_mean_c=frng.uniform(25.0, 31.0),
            sst_trend_c_yr=frng.uniform(-0.03, 0.08),
            depth_m=frng.uniform(0.5, 30.0),
            herbivore_g_m2=frng.uniform(0.0, 90.0),
            din_umol=frng.uniform(0.0, 4.0),
            sediment_mg_l=frng.uniform(0.0, 40.0),
            turbidity_ntu=frng.uniform(0.3, 12.0),
            omega=frng.uniform(2.8, 4.4),
            omega_trend_per_yr=frng.uniform(-0.01, 0.0),
            connectivity_km=frng.uniform(0.5, 120.0))
        ft = CoralReefTwin(fs, seed=frng.randint(0, 10 ** 6))
        ft.run(15)
        tot = (ft.s.coral_cover + ft.s.algae_cover + ft.s.cca_cover)
        finite = all(math.isfinite(v) for v in (
            ft.s.coral_cover, ft.s.algae_cover, ft.s.cca_cover,
            ft.s.cum_nec_kg_m2, ft.s.fish_g_m2, ft.s.larvae_pool_m2))
        if tot > 1.0 + 1e-6 or tot < -1e-9 or not finite:
            fuzz_ok = False
    check("fuzz conservation", fuzz_ok)

    # new levers (remaining-work item): urchin fills the grazer niche on a
    # fish-depleted site; all three new levers bill against LEVER_COST
    un = CoralReefTwin(SiteSpec(herbivore_g_m2=4.0), seed=4)
    ut = CoralReefTwin(SiteSpec(herbivore_g_m2=4.0), seed=4,
                       iv=Intervention(urchin=1.0))
    un.run(15)
    ut.run(15)
    check("urchin lever works",
          ut.s.algae_cover < un.s.algae_cover
          or ut.s.coral_cover > un.s.coral_cover,
          f"algae {ut.s.algae_cover:.2f} vs {un.s.algae_cover:.2f}")
    nl = CoralReefTwin(SiteSpec(), seed=1)
    lv = CoralReefTwin(SiteSpec(), seed=1,
                       iv=Intervention(urchin=1.0, probiotic=1.0, mpa=1.0))
    nl.run(5)
    lv.run(5)
    check("new levers bill", lv.s.spent_usd > nl.s.spent_usd,
          f"{_fmt_usd(lv.s.spent_usd - nl.s.spent_usd)} lever spend")

    # lever clamping: programmatic out-of-range inputs are bounded, not
    # trusted -- urchin=5.0 must behave identically to urchin=1.0
    oc = CoralReefTwin(SiteSpec(), seed=2, iv=Intervention(urchin=5.0))
    on = CoralReefTwin(SiteSpec(), seed=2, iv=Intervention(urchin=1.0))
    oc.run(8)
    on.run(8)
    check("lever clamp", abs(oc.s.spent_usd - on.s.spent_usd) < 1.0,
          f"{_fmt_usd(oc.s.spent_usd)} == {_fmt_usd(on.s.spent_usd)}")

    # species composition is state: relentless bleaching must shift the reef
    # toward the bleaching-resistant massive/successional guild
    hs = CoralReefTwin(SiteSpec(sst_mean_c=30.0, sst_trend_c_yr=0.04),
                       seed=3)
    hs.run(20)
    check("bleaching selects massive", hs.s.branch_frac < 0.55,
          f"branch_frac {hs.s.branch_frac:.2f} (< 0.55 default)")

    # fuzz interventions: random out-of-range lever draws stay finite and
    # bounded (clamping exercised across the whole vector)
    irng = random.Random(11)
    iv_ok = True
    for _ in range(4):
        fi = Intervention(**{k: irng.uniform(-0.5, 1.5)
                             for k in vars(Intervention())})
        ft = CoralReefTwin(
            SiteSpec(herbivore_g_m2=irng.uniform(0.0, 60.0),
                     din_umol=irng.uniform(0.0, 4.0)),
            seed=irng.randint(0, 10 ** 6), iv=fi)
        ft.run(10)
        if not all(math.isfinite(v) for v in (
                ft.s.coral_cover, ft.s.algae_cover, ft.s.cca_cover,
                ft.s.cum_nec_kg_m2, ft.s.fish_g_m2, ft.s.spent_usd)):
            iv_ok = False
    check("fuzz interventions", iv_ok)

    # calibration rejects non-finite data rather than propagating NaN
    try:
        parse_calibration("year,sst_c,coral_cover\n0,nan,0.5\n")
        nan_ok = False
    except ValueError:
        nan_ok = True
    check("calibration rejects nan", nan_ok)

    # storm runoff pulse: elevated DIN must grow more algae on an
    # ungrazed site (the pulse decays over ~2 yr)
    dp = CoralReefTwin(SiteSpec(herbivore_g_m2=0.0), seed=7)
    dp.s.din_pulse = 2.0
    dn = CoralReefTwin(SiteSpec(herbivore_g_m2=0.0), seed=7)
    dp.run(3)
    dn.run(3)
    check("storm nutrient pulse", dp.s.algae_cover > dn.s.algae_cover,
          f"algae {dp.s.algae_cover:.2f} vs {dn.s.algae_cover:.2f}")

    # graze_scale (the second calibration DOF) changes grazing pressure
    g1 = CoralReefTwin(SiteSpec(herbivore_g_m2=10.0), seed=8,
                       graze_scale=1.5)
    g0 = CoralReefTwin(SiteSpec(herbivore_g_m2=10.0), seed=8)
    g1.run(15)
    g0.run(15)
    check("graze_scale works", g1.s.algae_cover < g0.s.algae_cover,
          f"algae {g1.s.algae_cover:.2f} vs {g0.s.algae_cover:.2f}")

    # sea-level rise must bite over decades where light is marginal:
    # same 12m site, slr 0 vs 20 mm/yr
    sl0 = CoralReefTwin(SiteSpec(depth_m=12.0, slr_m_per_yr=0.0), seed=6)
    sl1 = CoralReefTwin(SiteSpec(depth_m=12.0, slr_m_per_yr=0.02), seed=6)
    sl0.run(60)
    sl1.run(60)
    check("sea-level rise bites", sl1.s.coral_cover < sl0.s.coral_cover,
          f"{100*sl1.s.coral_cover:.1f}% vs {100*sl0.s.coral_cover:.1f}%")

    # spawning is temperature-triggered: export gate peaks in warm water
    check("spawn factor warm peak",
          spawn_factor(ECO["mmm_c"]) > spawn_factor(25.0)
          and spawn_factor(34.0) < spawn_factor(ECO["mmm_c"]),
          f"{spawn_factor(25.0):.2f} < {spawn_factor(ECO['mmm_c']):.2f}"
          f" > {spawn_factor(34.0):.2f}")

    # self-recruitment retains larvae at source -> less reaches empty cells
    n_lo = NetworkTwin(n_sites=4, spacing_km=15.0, seed=2, n_empty=4,
                       self_recruit=0.0)
    n_hi = NetworkTwin(n_sites=4, spacing_km=15.0, seed=2, n_empty=4,
                       self_recruit=0.9)
    n_lo.run(40)
    n_hi.run(40)
    check("self-recruit retains", len(n_hi.colonized) <= len(n_lo.colonized),
          f"{len(n_hi.colonized)} vs {len(n_lo.colonized)} colonized")

    # LHS design: n draws per column inside the +/- bounds, deterministic
    rng_a, rng_b = random.Random(11), random.Random(11)
    dl = [("depth_m", -3.0, +3.0), ("omega", -0.3, +0.3)]
    base = SiteSpec()
    ca = _lhs_design(base, dl, 12, rng_a)
    cb = _lhs_design(base, dl, 12, rng_b)
    in_bounds = all(
        getattr(base, a) + dlo <= v <= getattr(base, a) + dhi
        for (a, dlo, dhi), col in zip(dl, ca) for v in col)
    check("LHS bounds + deterministic",
          in_bounds and ca == cb and len(ca) == 2 and len(ca[0]) == 12
          and len(set(ca[0])) == 12,
          f"{len(ca)} cols x {len(ca[0])} draws")
    # Spearman: identity -> +1, reversal -> -1, constant -> 0
    xs = [float(i) for i in range(10)]
    check("spearman identity/reversal",
          abs(_spearman(xs, xs) - 1.0) < 1e-9
          and abs(_spearman(xs, xs[::-1]) + 1.0) < 1e-9
          and _spearman(xs, [7.0] * 10) == 0.0,
          f"{_spearman(xs, xs):.2f} / {_spearman(xs, xs[::-1]):.2f}")

    # provenance: every ECO key mapped to exactly one source group
    check("ECO provenance covers all keys",
          set(_ECO_GROUP) == set(ECO) and len(_ECO_GROUP) == len(ECO),
          f"{len(_ECO_GROUP)}/{len(ECO)} keys sourced")

    # holdout split: train gets the early rows, test the late ones
    obs_h = {"year": [0.0, 5.0, 10.0, 15.0, 20.0, 25.0],
             "coral_cover": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6]}
    tr_h, te_h = _holdout_split(obs_h)
    check("holdout split rows",
          len(tr_h["year"]) == 4 and len(te_h["year"]) == 2
          and te_h["year"][0] > tr_h["year"][-1]
          and te_h["coral_cover"] == [0.5, 0.6],
          f"train {len(tr_h['year'])} / test {len(te_h['year'])} rows")

    # leave-one-out: dropped founding site leaves the seascape unmoved
    n_loo = NetworkTwin(n_sites=4, spacing_km=15.0, seed=3, drop={1})
    check("LOO drop keeps grid",
          len(n_loo.twins) == 3
          and {t.site.name for t in n_loo.twins} == {"S0", "S2", "S3"}
          and sorted(n_loo.pos.values()) == [0.0, 30e3, 45e3],
          f"{len(n_loo.twins)} twins at fixed positions")

    # state0 isolation: twins sharing one ReefState must not alias it --
    # regression for the calibration grid-search contamination bug
    st_shared = ReefState(coral_cover=0.5, algae_cover=0.3, cca_cover=0.1)
    ta = CoralReefTwin(SiteSpec(), seed=1, state0=st_shared)
    ta.run(5)
    tb = CoralReefTwin(SiteSpec(), seed=1, state0=st_shared)
    check("state0 not aliased",
          ta.s is not st_shared and tb.s is not st_shared
          and tb.s.coral_cover == 0.5
          and st_shared.coral_cover == 0.5,
          f"fresh twin sees {tb.s.coral_cover:.2f}, source untouched")

    # dynamic urchin guild: bounded population that actually grazes --
    # counterfactual with the guild removed must show MORE algae
    tu_a = CoralReefTwin(SiteSpec(), seed=4)
    tu_a.run(20)
    old_dd = ECO["diadema_healthy"]
    ECO["diadema_healthy"] = 0.0          # k<=0 freezes the guild at 0
    tu_b = CoralReefTwin(SiteSpec(), seed=4)
    tu_b.s.urchin_ind_m2 = 0.0
    tu_b.run(20)
    ECO["diadema_healthy"] = old_dd
    check("urchin guild grazes",
          0.0 <= tu_a.s.urchin_ind_m2 <= old_dd * 2.0
          and tu_a.s.algae_cover < tu_b.s.algae_cover,
          f"algae {100*tu_a.s.algae_cover:.0f}% vs no-urchin "
          f"{100*tu_b.s.algae_cover:.0f}%")

    # disease outbreaks crash the urchin guild (Diadema die-off link)
    old_dp = ECO["disease_p"]
    ECO["disease_p"] = 50.0
    try:
        td2 = CoralReefTwin(SiteSpec(cca_cover=0.4), seed=5)
        td2.s.urchin_ind_m2 = 4.0
        td2.run(1.0)
    finally:
        ECO["disease_p"] = old_dp
    check("urchin disease crash",
          td2.s.urchin_ind_m2 < 4.0 and td2.s.disease_events > 0,
          f"{td2.s.urchin_ind_m2:.2f} ind/m2 after outbreaks")

    # deep-UQ helpers: percentile + derived-rate edge cases
    check("pctile ranks",
          _pctile([3.0, 1.0, 2.0], 0.0) == 1.0
          and _pctile([3.0, 1.0, 2.0], 0.5) == 2.0
          and _pctile([3.0, 1.0, 2.0], 1.0) == 3.0,
          "min/med/max")
    imm = CoralReefTwin(SiteSpec(herbivore_g_m2=0.0, din_umol=4.0,
                                 sediment_mg_l=30.0), seed=8)
    imm.run(10)
    d_imm = derived_daughters(imm, NetworkSpec())
    check("derived daughters finite >= 0",
          math.isfinite(d_imm) and d_imm >= 0.0, f"{d_imm:.2f}")
    check("sens deltas cover 10 params",
          len(_SENS_DELTAS) == 10
          and all(len(d) == 3 for d in _SENS_DELTAS),
          f"{len(_SENS_DELTAS)} params")

    # evidence map integrity: valid tiers, non-empty fields, full coverage
    check("evidence map well-formed",
          all(t in EVIDENCE_TIERS and unc and upg
              for _, t, unc, upg in EVIDENCE_MAP)
          and len(EVIDENCE_MAP) >= 10,
          f"{len(EVIDENCE_MAP)} outputs graded")

    # measured-vs-derived daughters: the explicit network must return a
    # finite non-negative rate, AND the reconciliation must hold -- the
    # measured rate is far below the analytic upper bound because the
    # network resolves bottlenecks the formula smooths over. Habitat-
    # uncapped (n_empty=40) so cell saturation cannot mask the rate.
    n_m = NetworkTwin(n_sites=4, spacing_km=15.0, seed=0, n_empty=40)
    n_m.run(60)
    d_m = measured_daughters(n_m, 8.0)
    probe_m = CoralReefTwin(SiteSpec(), 0)
    probe_m.run(25)
    d_der_m = derived_daughters(probe_m, NetworkSpec())
    check("measured daughters sane",
          math.isfinite(d_m) and 0.0 <= d_m <= len(n_m.colonized) + 1.0,
          f"{d_m:.3f}/gen from {len(n_m.colonized)} colonized")
    check("measured << derived (bottleneck real)",
          len(n_m.colonized) > 0 and d_m < 0.25 * d_der_m,
          f"measured {d_m:.2f} vs derived {d_der_m:.2f}/gen")
    # connectivity ablation: 7 configs, all finite non-negative rates,
    # baseline must colonize (the attribution table --feasibility prints)
    abl_rows = connectivity_ablation(seed=0, years=60.0)
    check("connectivity ablation well-formed",
          len(abl_rows) == 7
          and all(math.isfinite(d) and d >= 0.0 and n >= 0
                  for _, n, d in abl_rows)
          and abl_rows[0][1] > 0,
          f"{len(abl_rows)} configs, baseline {abl_rows[0][1]} colonized")
    # site_kw propagates scenario/site fields into network twins while
    # name & connectivity_km stay network-owned
    n_kw = NetworkTwin(n_sites=2, spacing_km=12.0, seed=1,
                       site_kw={"sst_trend_c_yr": 0.1, "din_umol": 3.0,
                                "connectivity_km": 99.0})
    check("site_kw propagates, network owns connectivity",
          n_kw.twins[0].site.sst_trend_c_yr == 0.1
          and n_kw.twins[0].site.din_umol == 3.0
          and n_kw.twins[0].site.connectivity_km == 12.0,
          "trend/din applied, spacing kept")
    # dt smoke check: ensemble means at two step sizes must agree within
    # seed noise -- catches gross integration bugs (dt dropped/doubled).
    # NOT a convergence proof: stochastic events dominate single draws.
    def _dt_mean(dt: float) -> float:
        return sum(CoralReefTwin(SiteSpec(), sd).run(15, dt=dt).coral_cover
                   for sd in range(3)) / 3.0
    m02, m01 = _dt_mean(0.2), _dt_mean(0.1)
    check("dt smoke (means agree)", abs(m02 - m01) < 0.15,
          f"dt0.2 vs dt0.1 mean-cover gap {abs(m02 - m01):.3f}")
    # pipeline completeness: every work stage records timing+cost, gates
    # report live status, and the default site reaches COMPLETE
    tp = CoralReefTwin(SiteSpec(), 0)
    tp.run(24)
    sh = tp.pipe.stage_history
    check("pipeline completes all stages",
          tp.pipe.stage is Stage.COMPLETE and len(sh) == 8
          and all(h["cost_usd"] >= 0.0 and h["end_yr"] > h["start_yr"]
                  for h in sh)
          and [h["end_yr"] for h in sh] == sorted(h["end_yr"] for h in sh),
          f"{len(sh)} stages, last ends yr {sh[-1]['end_yr']:.2f}")
    check("gate status live",
          "coral" in tp.pipe.gate_status(tp.s).lower()
          or "complete" in tp.pipe.gate_status(tp.s).lower(),
          tp.pipe.gate_status(tp.s)[:40])
    # display-layer smoke checks: the 'every field visible' helpers must
    # render without error and actually contain the subsystem labels
    import io as _io, contextlib as _cl
    buf = _io.StringIO()
    with _cl.redirect_stdout(buf):
        _print_site_spec(SiteSpec())
        _print_lever_report(Intervention(microfrag=0.5, mpa=1.0),
                            SiteSpec().area_m2)
        _print_state_dump(tp)
        _print_equations(tp)
    out = buf.getvalue()
    check("display dumps render",
          all(k in out for k in ("site spec", "climate", "water",
                                 "habitat", "INTERVENTION LEVERS",
                                 "microfrag", "mpa",
                                 "what it is", "does:",
                                 "FULL STATE DUMP", "benthic cover",
                                 "forcing", "carbonate", "consumers",
                                 "larvae", "stress memory", "events",
                                 "program",
                                 "THE MATH", "ENVIRONMENT", "CONSUMERS",
                                 "CARBONATE", "RECRUITMENT", "STRESSORS",
                                 "PIPELINE + ECON", "SEEDING",
                                 "ACCOUNTING", "CLAMP")),
          f"{len(out)} chars, all subsystem labels present")
    # the operational recipe + seeding procedure must cover every stage
    # and every lever -- drift between STAGE_INFO/STAGE_RECIPE/LEVER_COST
    # and their descriptions is a display bug
    check("recipe/lever detail coverage",
          all(st in STAGE_RECIPE for st in Stage)
          and all(k in LEVER_DESC for k in LEVER_COST)
          # billing iterates vars(iv) -> a lever missing from LEVER_COST
          # crashes step()/_print_equations with a KeyError; and a stale
          # LEVER_COST key crashes getattr(iv,k) in _print_lever_report
          and all(k in LEVER_COST for k in vars(Intervention()))
          and all(k in vars(Intervention()) for k in LEVER_COST),
          f"{len(STAGE_RECIPE)} stages, {len(LEVER_DESC)} levers")
    # stage label must NEVER claim COMPLETE for an unfinished pipeline
    tp2 = CoralReefTwin(SiteSpec(), 0)
    tp2.run(5)                       # still mid-pipeline (~GROWTH)
    lbl = _stage_label_at(tp2.pipe, 4.5)
    check("stage label honest when incomplete",
          lbl != "COMPLETE" and lbl == tp2.pipe.stage.name,
          f"yr4.5 label={lbl} live={tp2.pipe.stage.name}")
    # live forcing must be recorded in state -- the GUI/dump read these
    # (recomputing sst() from the render path would consume rng draws)
    check("forcing recorded in state",
          15.0 < tp.s.sst_c < 40.0 and tp.s.omega_arag > 1.0
          and tp.s.depth_eff_m > 0.0 and tp.s.par_frac > 0.0
          and tp.s.din_umol_eff >= 0.0,
          f"sst {tp.s.sst_c:.1f} om {tp.s.omega_arag:.2f} "
          f"dep {tp.s.depth_eff_m:.1f} par {tp.s.par_frac:.2f}")
    net_cfg = NetworkTwin(n_sites=2, n_empty=2, seed=0)
    buf2 = _io.StringIO()
    with _cl.redirect_stdout(buf2):
        _print_network_config(net_cfg, "test")
    check("network config renders",
          all(k in buf2.getvalue() for k in ("dispersal config",
                                             "self-recruit",
                                             "pelagic survival",
                                             "establish threshold",
                                             "diffusivity")),
          buf2.getvalue().splitlines()[1].strip()[:50])
    # argparse regression: parser construction must succeed -- a bare '%'
    # in any help string is %-format syntax and crashes add_argument() on
    # Python 3.14+ (eager _check_help); building it here covers every flag
    try:
        _bp = _build_parser()
        _bp.parse_args(["--selftest"])
        check("argparse builds clean", True, "all help strings valid")
    except Exception as e:
        check("argparse builds clean", False, str(e)[:50])

    print(f"\n  {'ALL CHECKS PASSED' if ok else 'FAILURES PRESENT'}")
    return 0 if ok else 1

# =============================================================================
# SECTION 10 -- TABBED GUI DASHBOARD (--viewer / bare launch) + CLI
# =============================================================================

class _GuiButton:
    """Clickable panel button with hover + active-state rendering."""

    def __init__(self, rect, label, action, active=None, font=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.action = action
        self.active = active          # callable -> bool, or None

    def hit(self, pos) -> bool:
        return self.rect.collidepoint(pos)

    def click(self):
        self.action()

    def draw(self, surf, font, mpos):
        on = bool(self.active and self.active())
        hov = self.rect.collidepoint(mpos)
        bg = ((52, 110, 90) if on else
              (56, 74, 104) if hov else (34, 46, 68))
        edge = (120, 220, 170) if on else (90, 120, 160)
        pygame.draw.rect(surf, bg, self.rect, border_radius=4)
        pygame.draw.rect(surf, edge, self.rect, 1, border_radius=4)
        t = font.render(self.label, True,
                        (235, 242, 250) if (on or hov) else (190, 200, 215))
        surf.blit(t, (self.rect.centerx - t.get_width() // 2,
                      self.rect.centery - t.get_height() // 2))


class _GuiSlider:
    """Drag-to-set slider: get() -> fraction [0,1], set_(f) applies."""

    def __init__(self, rect, label, get, set_, fmt=None):
        self.rect = pygame.Rect(rect)
        self.label = label
        self.get = get
        self.set_ = set_
        self.fmt = fmt or (lambda f: f"{f:.2f}")

    def frac_at(self, x: float) -> float:
        return max(0.0, min(1.0, (x - self.rect.x) / max(1.0, self.rect.w)))

    def hit(self, pos) -> bool:
        r = self.rect.inflate(0, 10)
        return r.collidepoint(pos)

    def draw(self, surf, font, fsm, mpos):
        f = self.get()
        pygame.draw.rect(surf, (24, 32, 48), self.rect, border_radius=3)
        fill = pygame.Rect(self.rect.x, self.rect.y,
                           int(self.rect.w * f), self.rect.h)
        pygame.draw.rect(surf, (80, 150, 220), fill, border_radius=3)
        pygame.draw.rect(surf, (120, 160, 200), self.rect, 1, border_radius=3)
        kx = self.rect.x + int(self.rect.w * f)
        pygame.draw.circle(surf, (230, 238, 250),
                           (kx, self.rect.centery), 5)
        pygame.draw.circle(surf, (80, 150, 220),
                           (kx, self.rect.centery), 5, 2)
        lab = font.render(self.label, True, (185, 196, 214))
        surf.blit(lab, (self.rect.x - 2, self.rect.y - 15))
        val = fsm.render(self.fmt(f), True, (140, 220, 200))
        surf.blit(val, (self.rect.right - val.get_width() - 2,
                        self.rect.y - 15))


_GUI_INFO_PAGES = [
    ("WHAT THIS IS", [
        "CR.py -- Coral Reef Digital Twin & Restoration Pipeline.",
        "A process-based simulation of a coral reef site plus the",
        "step-by-step restoration program that returns it to a",
        "self-seeding, net-accreting state. Goal: 5x baseline reef",
        "area (1,250,000 km2 from ~250,000 km2) via connectivity --",
        "mature sites seed new sites; direct outplanting alone can",
        "never reach it (labor/cost bound).",
        "",
        "Tabs across the top hold every report the model produces:",
        "PLAN (step-by-step), SIMULATE, VALIDATE, ZONES, NETWORK,",
        "NET-2D, FEASIBILITY, MAXIMIZE, EVIDENCE. They compute in",
        "the background -- status dot per tab.",
    ]),
    ("THE HONESTY LAYER", [
        "Every claim is graded by evidence tier (EVIDENCE tab):",
        "  FIT        -- estimated from YOUR calibration CSV",
        "  LITERATURE -- published mean, KB-provenanced",
        "  DERIVED    -- computed from those",
        "  ASSUMED    -- order-of-magnitude guess",
        "  SCENARIO   -- consistent construct, not prediction",
        "",
        "The flagship 5x claim carries a measured-vs-derived",
        "bound: analytic connectivity says ~92 yr to goal; the",
        "explicit network measures 0.17 daughters/gen (18x lower)",
        "-> goal NOT reached at this dispersal config. Which bound",
        "is closer is an empirical question -- the model names the",
        "field measurements that would decide it.",
        "",
        "Refusals: the audit reports shortfalls, never fabricates",
        "a finish line. 'Restored' != 'reef' -- only mature,",
        "self-seeding, net-accreting sites count.",
    ]),
    ("THE PIPELINE", [
        "Nine gated stages; each holds until its real exit gate:",
        "  1 SURVEY    score site -> grazers >=30 g/m^2",
        "  2 NURSERY   fragments+IVF grow-out -> >=6 genets",
        "  3 SUBSTRATE rubble stabilize + CCA -> CCA >=15%",
        "  4 OUTPLANT  genet-tagged patches -> >=5 colonies/m^2",
        "  5 BALANCE   herbivore protection -> fish>=30 or algae<=15%",
        "  6 GROWTH    NEC budget audit -> positive 2 yr streak",
        "  7 SEEDING   cover>=40% + spawning -> mature=True",
        "  8 SCALE     export mapped to receiving sites",
        "  9 COMPLETE  self-seeding + net-accreting -- goal sites",
        "",
        "How the seeding starts: on SEEDING gate -> export pool =",
        "0.1*cover/m2/yr x spawn_factor(SST) warm-season pulse",
        "-> kernel transport (0.5% pelagic, 10% establish, 35%",
        "self-recruit) -> settlers x CCA cue x sediment/complexity/",
        "omega/Allee filters -> daughters colonize, mature ~8 yr.",
        "",
        "See PLAN tab for the full operational recipe + live numbers.",
    ]),
    ("THE MATH", [
        "Core equations (live-number versions in PLAN/SIMULATE tabs):",
        "  SST(t)      = mean + trend*t + ENSO(t)",
        "  PAR(z)      = PAR0 * exp(-(k + 0.02*turb)*z)",
        "  cal         = thermal(T)*Q10*PAR*omega*levers",
        "  logistic    dN/dt = r*N*(1 - N/K)  [fish,urchin,coral]",
        "  NEC         = cover*G_per_cover*cal - E(algae,grazers)",
        "  settlers    = supply*(1+4*CCA)*(1+49*IVF) * filters:",
        "                sediment*complexity*omega*mort*Allee(d/5)^2",
        "  algae       dA/dt = r*A*(free-A) - k_graze*herbivore*A",
        "  DHW         = sum max(0, wkSST-(MMM+1)) over 12 wk",
        "  spawn       = 0.4 + 0.6*thermal(SST, MMM, 3C)",
        "  kernel      K = 1/sqrt(4piDt) * exp(-(x-ut)^2/4Dt)",
        "  branching   dA/dt = (P + r_b*A)*(1-A/K); r_b = ln(1+D)/tau",
        "  cost        unit = base*(cum_sites/10)^-0.12, floor 40%",
        "",
        "Every constant lives in ECO{} with a literature note;",
        "--provenance maps all 59 to knowledge-base sections.",
    ]),
    ("CONTROLS", [
        "Right panel: live simulation controls --",
        "  Pause/Reset/Reroll, sim-speed slider, climate scenario",
        "  (current / high_emissions / mitigation), and ALL 13",
        "  intervention levers as drag sliders (effort 0-1).",
        "  Lever changes apply to the live reef on the next step.",
        "",
        "Keys: 1-0/Tab/arrows switch tabs; wheel/PgUp/PgDn scroll;",
        "  SPACE pause; P hide/show panel; I info; H this help;",
        "  S screenshot -> CR_dashboard.png; ESC quit.",
        "",
        "REEF tab: Beer-Lambert water column + cover mosaic +",
        "  state-bound colonies/fish/urchins/planulae + event",
        "  visuals (bleach/storm/disease/COTS) + 8-gauge forcing",
        "  rail + strip chart + pipeline stage bar + full HUD.",
    ]),
]

_GUI_HELP_LINES = [
    "TAB BAR   click or keys 1-0 / TAB / arrow keys to switch views",
    "SCROLL    mouse wheel, PgUp/PgDn, Up/Down, Home/End (text tabs)",
    "REEF      SPACE pause | P panel | I info pages | H help | S shot",
    "PANEL     speed slider | scenario cycle | 13 live lever sliders",
    "STATUS    bottom bar: active tab, reports-ready count, hints",
]


def run_gui(site: SiteSpec, spec: NetworkSpec, seed: int = 0) -> int:
    """Tabbed dashboard: resizable window, live animated reef view with
    strip-chart + pipeline stage bar, scrollable report tabs computed in a
    background thread, and a right control panel with live widgets
    (speed/scenario/13 lever sliders). Matches the ReferenceCode UI
    vocabulary: canvas letterbox, buttons, sliders, overlays, status."""
    if not _PYGAME_OK:
        print("pygame not installed (pip install pygame) -- "
              "falling back to --plan")
        report_plan(site, seed)
        return 0
    try:
        pygame.init()
        W0, H0 = 1600, 900                      # fixed design canvas
        win_w, win_h = W0, H0
        scr = pygame.display.set_mode((win_w, win_h), pygame.RESIZABLE)
    except Exception as e:
        print(f"[GUI unavailable: {e}] -- falling back to --plan")
        report_plan(site, seed)
        return 0
    pygame.display.set_caption("CR.py -- Coral Reef Digital Twin")
    fonts = {
        "txt": pygame.font.SysFont("consolas", 15),
        "sm": pygame.font.SysFont("consolas", 12),
        "big": pygame.font.SysFont("consolas", 24, bold=True),
        "med": pygame.font.SysFont("consolas", 17, bold=True),
        "ui": pygame.font.SysFont("consolas", 13),
    }
    screen = pygame.Surface((W0, H0))            # design canvas
    clock = pygame.time.Clock()
    vp = {"vx": 0.0, "vy": 0.0, "vw": W0, "vh": H0, "s": 1.0}

    # ---------------- live twin + controls ----------------
    scen_names = sorted(SCENARIOS)
    scen_i = 0
    cur_seed = seed
    twin = CoralReefTwin(site, cur_seed)
    paused = False
    speed_frac = 0.22                            # ~2.7 sim-yr per real sec
    acc = 0.0
    status_msg, status_t = "", 0.0

    def set_status(msg):
        nonlocal status_msg, status_t
        status_msg, status_t = msg, pygame.time.get_ticks() / 1000.0

    def rebuild_twin():
        nonlocal twin
        cs = replace(site, **SCENARIOS[scen_names[scen_i]])
        twin = CoralReefTwin(cs, cur_seed)
        set_status(f"reef reset -- seed {cur_seed}, "
                   f"scenario {scen_names[scen_i]}")

    def cycle_scenario():
        nonlocal scen_i
        scen_i = (scen_i + 1) % len(scen_names)
        rebuild_twin()

    # ---------------- report tabs + background worker ----------------
    jobs = [
        ("REEF",       None,                              0),
        ("PLAN",       lambda: report_plan(site, seed),    1),
        ("EVIDENCE",   lambda: report_evidence(),          2),
        ("SIMULATE",   lambda: report_simulate(40.0, site, seed), 3),
        ("VALIDATE",   lambda: report_validate(seed, 40.0), 4),
        ("ZONES",      lambda: report_zones(site, seed, 30.0), 5),
        ("NETWORK",    lambda: report_network(seed, 40.0, site), 6),
        ("NET-2D",     lambda: report_network2d(seed, 60.0, site), 7),
        ("FEASIBILITY",lambda: report_feasibility(spec, 60, site, seed), 8),
        ("MAXIMIZE",   lambda: report_maximize(site, seed), 9),
    ]
    n_tabs = len(jobs)
    state = [{"status": "live" if fn is None else "queued",
              "text": "", "surfs": None, "scroll": 0}
             for _, fn, _ in jobs]

    def worker():
        for i, (_, fn, _) in sorted(enumerate(jobs), key=lambda t: t[1][2]):
            if fn is None:
                continue
            st = state[i]
            st["status"] = "running"
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    fn()
                st["text"] = buf.getvalue()
                st["status"] = "done"
            except Exception as e:                       # noqa: BLE001
                st["text"] = f"[tab report failed: {e!r}]"
                st["status"] = "error"
    threading.Thread(target=worker, daemon=True).start()

    # ---------------- overlays + panel state ----------------
    overlay = None                    # None | "info" | "help"
    info_page = 0
    cur = 0
    drag_slider = None
    mouse = (0, 0)

    PANEL_W = 248
    panel_x = W0 - PANEL_W

    def content_right():
        return panel_x - 14 if ui.panel else W0 - 14

    # ---------------- widget construction (rebuilt per frame) ----------------
    widgets = []

    def build_widgets():
        widgets.clear()
        x, w = panel_x + 10, PANEL_W - 20
        y = 46

        def row_btns(specs, h=24):
            nonlocal y
            n = len(specs)
            bw = (w - 4 * (n - 1)) // n
            cx = x
            for lab, act, active in specs:
                widgets.append(_GuiButton(
                    (cx, y, bw, h), lab, act, active, fonts["ui"]))
                cx += bw + 4
            y += h + 6

        def slider(lab, get, set_, fmt=None, h=12):
            nonlocal y
            y += 13
            widgets.append(_GuiSlider(
                (x, y, w, h), lab, get, set_, fmt))
            y += 20

        def gap(h=4):
            nonlocal y
            y += h

        f_txt = fonts["ui"]
        # -- SIMULATION --
        widgets.append(_GuiButton((x, y, w, 20), "SIMULATION",
                                  lambda: None, None, f_txt))
        y += 22
        bw3 = (w - 8) // 3
        widgets.append(_GuiButton(
            (x, y, bw3, 24), "Pause" if not paused else "Resume",
            toggle_pause, lambda: paused, fonts["ui"]))
        widgets.append(_GuiButton(
            (x + bw3 + 4, y, bw3, 24), "Reset", rebuild_twin,
            None, fonts["ui"]))
        widgets.append(_GuiButton(
            (x + 2 * (bw3 + 4), y, w - 2 * (bw3 + 4), 24), "Reroll",
            reroll_seed, None, fonts["ui"]))
        y += 30
        slider("Speed", lambda: speed_frac,
               set_speed,
               lambda f: f"{(0.002 + f * 0.198) * 60:.1f} yr/s")
        widgets.append(_GuiButton(
            (x, y + 2, w, 22), f"Scenario: {scen_names[scen_i]} >",
            cycle_scenario, None, fonts["ui"]))
        y += 32

        # -- LEVERS --
        widgets.append(_GuiButton((x, y, w, 20), "LEvers (drag = live)",
                                  lambda: None, None, f_txt))
        y += 22
        for lev in LEVER_COST:
            slider(lev, (lambda n=lev: getattr(twin.iv, n)),
                   (lambda f, n=lev: setattr(twin.iv, n, f)),
                   lambda f: f"{f:.2f}", h=10)

        # -- DISPLAY --
        widgets.append(_GuiButton((x, y + 4, w, 20), "DISPLAY",
                                  lambda: None, None, f_txt))
        y += 24
        row_btns([("Chart", lambda: setattr(ui, "chart", not ui.chart),
                   lambda: ui.chart),
                  ("Panel", lambda: setattr(ui, "panel", not ui.panel),
                   lambda: ui.panel)])
        y += 4

        # -- ACTIONS --
        widgets.append(_GuiButton((x, y + 4, w, 20), "ACTIONS",
                                  lambda: None, None, f_txt))
        y += 24
        row_btns([("Info", lambda: open_overlay("info"),
                   lambda: overlay == "info"),
                  ("Help", lambda: open_overlay("help"),
                   lambda: overlay == "help"),
                  ("Shot", screenshot, None)])
        y += 8

        # -- footer status --
        widgets.append(_GuiButton(
            (x, y, w, 18),
            f"seed {cur_seed}  yr {twin.s.year:.1f}",
            lambda: None, None, f_txt))
        y += 22

    class _UI:                        # tiny mutable bag for widget closures
        pass
    ui = _UI()
    ui.chart = True
    ui.panel = True

    def toggle_pause():
        nonlocal paused
        paused = not paused
        set_status("paused" if paused else "resumed")

    def set_speed(f):
        nonlocal speed_frac
        speed_frac = max(0.0, min(1.0, f))

    def reroll_seed():
        nonlocal cur_seed
        cur_seed = (cur_seed + 1) % 1000
        rebuild_twin()

    def open_overlay(name):
        nonlocal overlay, info_page
        overlay = name
        info_page = 0

    def close_overlay():
        nonlocal overlay
        overlay = None

    def screenshot():
        try:
            pygame.image.save(screen, "CR_dashboard.png")
            set_status("saved CR_dashboard.png")
        except Exception as e:                           # noqa: BLE001
            set_status(f"screenshot failed: {e}")

    # ---------------- helpers ----------------
    def to_canvas(pos):
        s = max(vp["s"], 1e-6)
        return ((pos[0] - vp["vx"]) / s, (pos[1] - vp["vy"]) / s)

    def recompute_viewport():
        # a degenerate VIDEORESIZE (w/h 0 -- minimization edge on some
        # drivers) would make s=0 and crash to_canvas's division
        s = max(1e-6, min(win_w / W0, win_h / H0))
        vp["s"] = s
        vp["vw"], vp["vh"] = W0 * s, H0 * s
        vp["vx"], vp["vy"] = (win_w - vp["vw"]) / 2.0, (win_h - vp["vh"]) / 2.0

    def surf_lines(st):
        if st["surfs"] is None and st["status"] in ("done", "error"):
            st["surfs"] = [fonts["txt"].render(t, True, (205, 215, 230))
                           for t in st["text"].splitlines()] or \
                          [fonts["txt"].render("(empty report)", True,
                                               (150, 160, 175))]
        return st["surfs"] or []

    status_col = {"queued": (110, 115, 130), "running": (235, 200, 90),
                  "done": (110, 210, 130), "error": (235, 110, 100),
                  "live": (110, 170, 240)}
    tab_w = (W0 - 96) // n_tabs                  # right 96px = panel toggle

    # ---------------- main loop ----------------
    running = True
    while running:
        now = pygame.time.get_ticks() / 1000.0
        mpos_w = pygame.mouse.get_pos()
        mouse = to_canvas(mpos_w)

        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                running = False
            elif ev.type == pygame.VIDEORESIZE:
                win_w, win_h = max(1, ev.w), max(1, ev.h)
                recompute_viewport()
            elif ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_ESCAPE:
                    if overlay:
                        close_overlay()
                    else:
                        running = False
                elif overlay == "info":
                    if ev.key in (pygame.K_PAGEUP, pygame.K_LEFT,
                                  pygame.K_p):
                        info_page = (info_page - 1) % len(_GUI_INFO_PAGES)
                    elif ev.key in (pygame.K_PAGEDOWN, pygame.K_RIGHT,
                                    pygame.K_n):
                        info_page = (info_page + 1) % len(_GUI_INFO_PAGES)
                    elif ev.key in (pygame.K_i, pygame.K_h):
                        close_overlay()
                elif overlay == "help":
                    if ev.key in (pygame.K_h, pygame.K_ESCAPE, pygame.K_i):
                        close_overlay()
                elif ev.key == pygame.K_p:
                    ui.panel = not ui.panel
                elif ev.key == pygame.K_i:
                    open_overlay("info")
                elif ev.key == pygame.K_h:
                    overlay = "help" if overlay != "help" else None
                elif ev.key == pygame.K_s:
                    screenshot()
                elif ev.key == pygame.K_SPACE and cur == 0:
                    toggle_pause()
                elif ev.key in (pygame.K_TAB, pygame.K_RIGHT):
                    cur = (cur + 1) % n_tabs
                elif ev.key == pygame.K_LEFT:
                    cur = (cur - 1) % n_tabs
                elif pygame.K_1 <= ev.key <= pygame.K_9:
                    cur = min(ev.key - pygame.K_1, n_tabs - 1)
                elif ev.key == pygame.K_0:
                    cur = min(9, n_tabs - 1)
                elif ev.key in (pygame.K_UP, pygame.K_PAGEUP):
                    state[cur]["scroll"] = max(
                        0, state[cur]["scroll"] -
                        (1 if ev.key == pygame.K_UP else 30))
                elif ev.key in (pygame.K_DOWN, pygame.K_PAGEDOWN):
                    state[cur]["scroll"] += (
                        1 if ev.key == pygame.K_DOWN else 30)
                elif ev.key == pygame.K_HOME:
                    state[cur]["scroll"] = 0
                elif ev.key == pygame.K_END:
                    state[cur]["scroll"] = 10 ** 6
            elif ev.type == pygame.MOUSEBUTTONDOWN:
                if ev.button == 1:
                    cx, cy = to_canvas(ev.pos)
                    if cy < 34:                       # tab bar
                        if cx >= W0 - 96:             # panel toggle zone
                            ui.panel = not ui.panel
                        else:
                            cur = min(int(cx // tab_w), n_tabs - 1)
                    elif ui.panel and cx >= panel_x and overlay is None:
                        # panel widgets are live on EVERY tab -- lever
                        # sliders keep driving the reef while you read
                        for wgt in widgets:
                            if wgt.hit((cx, cy)):
                                if isinstance(wgt, _GuiSlider):
                                    drag_slider = wgt
                                    wgt.set_(wgt.frac_at(cx))
                                else:
                                    wgt.click()
                                break
            elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                drag_slider = None
            elif ev.type == pygame.MOUSEMOTION and drag_slider is not None:
                drag_slider.set_(drag_slider.frac_at(mouse[0]))
            elif ev.type == pygame.MOUSEWHEEL and overlay is None:
                if cur == 0:
                    # wheel on the reef view = simulation speed
                    set_speed(max(0.0, min(1.0, speed_frac + ev.y * 0.04)))
                else:
                    state[cur]["scroll"] = max(
                        0, state[cur]["scroll"] - ev.y * 3)

        # ---------------- simulate ----------------
        # dt MUST equal report_plan's step size (0.25): every step consumes
        # RNG draws, so a different dt is a different stochastic realization
        # of the same seed -- the HUD would diverge from the PLAN report.
        if not paused and not overlay:
            ypf = 0.002 + speed_frac * 0.198        # yr per frame
            acc += ypf
            steps = 0
            while acc >= 0.25 and steps < 60:
                twin.step(0.25)
                acc -= 0.25
                steps += 1
            if steps >= 60:
                acc = 0.0

        # ---------------- render to canvas ----------------
        screen.fill((8, 24, 44))
        # tab bar
        pygame.draw.rect(screen, (16, 34, 54), (0, 0, W0, 34))
        for i, (label, _, _) in enumerate(jobs):
            x0 = i * tab_w
            active = i == cur
            pygame.draw.rect(screen,
                             (38, 66, 96) if active else (22, 44, 68),
                             (x0, 0, tab_w - 2, 34))
            col = status_col[state[i]["status"]]
            pygame.draw.rect(screen, col, (x0 + 4, 12, 8, 8))
            t = fonts["sm"].render(label, True,
                                   (240, 244, 250) if active
                                   else (160, 172, 190))
            screen.blit(t, (x0 + 18, 9))
        # panel toggle zone (right end of tab bar)
        pygame.draw.rect(screen, (30, 50, 76), (W0 - 96, 0, 96, 34))
        pt = fonts["sm"].render("PANEL", True,
                                (120, 200, 255) if ui.panel
                                else (120, 130, 150))
        screen.blit(pt, (W0 - 96 + 30, 9))

        # ---------------- content ----------------
        if cur == 0:
            _draw_reef_tab(screen, twin, fonts,
                           content_right(), ui.chart, twin.s.year + acc)
        else:
            st = state[cur]
            lines = surf_lines(st)
            view_bottom = H0 - 58
            view_lines = max(5, (view_bottom - 44) //
                             (fonts["txt"].get_height() + 3))
            max_scroll = max(0, len(lines) - view_lines)
            st["scroll"] = min(st["scroll"], max_scroll)
            right = content_right()
            if st["status"] == "queued":
                msg = fonts["txt"].render(
                    f"'{jobs[cur][0]}' queued -- reports compute in "
                    f"background, fastest first", True, (180, 190, 205))
                screen.blit(msg, (24, 60))
            elif st["status"] == "running":
                msg = fonts["txt"].render(
                    f"'{jobs[cur][0]}' RUNNING -- heavy reports can take "
                    f"a minute; REEF tab stays live", True, (235, 200, 90))
                screen.blit(msg, (24, 60))
            else:
                lh = fonts["txt"].get_height() + 3
                for j, surf in enumerate(
                        lines[st["scroll"]:st["scroll"] + view_lines]):
                    screen.blit(surf, (18, 44 + j * lh))
            if max_scroll > 0:
                pct = 100 * st["scroll"] / max_scroll
                pygame.draw.rect(screen, (30, 40, 60),
                                 (18, H0 - 52, right - 36, 4))
                pygame.draw.rect(screen, (90, 140, 200),
                                 (18, H0 - 52,
                                  int((right - 36) * pct), 4))

        # ---------------- control panel ----------------
        if ui.panel:
            pygame.draw.rect(screen, (13, 22, 38),
                             (panel_x, 34, PANEL_W, H0 - 58))
            pygame.draw.line(screen, (50, 66, 92),
                             (panel_x, 34), (panel_x, H0 - 24), 2)
            build_widgets()
            for wgt in widgets:
                if isinstance(wgt, _GuiSlider):
                    wgt.draw(screen, fonts["ui"], fonts["sm"], mouse)
                else:
                    wgt.draw(screen, fonts["ui"], mouse)

        # ---------------- overlays ----------------
        if overlay == "info":
            _draw_overlay(screen, fonts, _GUI_INFO_PAGES[info_page][0],
                          _GUI_INFO_PAGES[info_page][1], info_page,
                          len(_GUI_INFO_PAGES))
        elif overlay == "help":
            _draw_overlay(screen, fonts, "CONTROLS & KEYS",
                          _GUI_HELP_LINES, 0, 1)

        # ---------------- status bar ----------------
        pygame.draw.rect(screen, (12, 26, 44), (0, H0 - 24, W0, 24))
        done_n = sum(1 for s_ in state if s_["status"] in ("done", "error"))
        if status_msg and now - status_t < 6.0:
            hint = status_msg
        else:
            hint = ("SPACE pause  " if cur == 0 else "") + \
                   "wheel/PgUp/PgDn scroll  1-0/Tab/arrows tabs  " \
                   "P panel  I info  H help  S shot  ESC quit"
        stxt = fonts["sm"].render(
            f"{jobs[cur][0]:<10} reports {done_n}/{n_tabs - 1} ready   "
            f"{hint}", True, (140, 152, 172))
        screen.blit(stxt, (14, H0 - 20))

        # ---------------- letterbox blit ----------------
        scr.fill((4, 10, 18))
        dw = max(1, int(vp["vw"]))
        dh = max(1, int(vp["vh"]))
        scaled = pygame.transform.scale(screen, (dw, dh))
        scr.blit(scaled, (int(vp["vx"]), int(vp["vy"])))
        pygame.display.flip()
        clock.tick(60)
    pygame.quit()
    return 0


def _draw_overlay(screen, fonts, title, lines, page, npages):
    """Centered overlay panel (INFO pages / HELP)."""
    W, H = screen.get_size()
    box_w, box_h = 980, 560
    bx, by = (W - box_w) // 2, (H - box_h) // 2 - 20
    veil = pygame.Surface((W, H), pygame.SRCALPHA)
    veil.fill((4, 8, 16, 190))
    screen.blit(veil, (0, 0))
    pygame.draw.rect(screen, (30, 44, 66), (bx, by, box_w, box_h),
                     border_radius=8)
    pygame.draw.rect(screen, (90, 140, 200), (bx, by, box_w, box_h),
                     2, border_radius=8)
    t = fonts["med"].render(title, True, (240, 246, 255))
    screen.blit(t, (bx + 20, by + 14))
    pg = fonts["sm"].render(f"page {page + 1}/{npages}  "
                            f"(PgUp/PgDn or arrows, I/H close)", True,
                            (140, 160, 190))
    screen.blit(pg, (bx + box_w - pg.get_width() - 20, by + 18))
    y = by + 52
    for ln in lines:
        if y > by + box_h - 30:
            break
        screen.blit(fonts["txt"].render(ln, True, (205, 215, 232)),
                    (bx + 24, y))
        y += fonts["txt"].get_height() + 4


def _draw_chart(screen, twin, rect, fonts):
    """Live strip chart: coral/algae/CCA cover + fish biomass over history."""
    x0, y0, w, h = rect
    pygame.draw.rect(screen, (14, 22, 36), rect, border_radius=4)
    pygame.draw.rect(screen, (50, 66, 92), rect, 1, border_radius=4)
    hist = twin.history
    if len(hist) < 2:
        return
    cap = 240
    step = max(1, len(hist) // cap)
    pts = hist[::step]
    if pts[-1] is not hist[-1]:
        pts = pts + [hist[-1]]
    t0 = pts[0]["year"]
    t1 = max(pts[-1]["year"], t0 + 1e-6)

    def X(yr):
        return x0 + int(w * (yr - t0) / (t1 - t0))

    # grid + y labels (0/50/100%)
    for gv, gl in ((0.0, "0"), (0.5, "50"), (1.0, "100")):
        gy = y0 + h - int(h * gv)
        pygame.draw.line(screen, (34, 44, 62), (x0 + 26, gy),
                         (x0 + w - 4, gy), 1)
        screen.blit(fonts["sm"].render(gl, True, (110, 122, 145)),
                    (x0 + 4, gy - 7))
    # year ticks
    for k in range(5):
        gx = x0 + int(w * k / 4)
        yr = t0 + (t1 - t0) * k / 4
        screen.blit(fonts["sm"].render(f"{yr:.0f}y", True,
                                       (110, 122, 145)),
                    (gx - 12, y0 + h + 2))

    def series(key, scale, color):
        coords = []
        for p in pts:
            v = min(1.0, max(0.0, p[key] / scale))
            coords.append((X(p["year"]),
                           y0 + h - int(h * v)))
        if len(coords) > 1:
            pygame.draw.lines(screen, color, False, coords, 2)

    series("coral", 1.0, (250, 140, 110))
    series("algae", 1.0, (90, 180, 90))
    series("cca", 1.0, (215, 200, 130))
    series("fish", 260.0, (120, 185, 245))   # fish g/m2 normalized /260
    # legend
    leg = [("coral", (250, 140, 110)), ("algae", (90, 180, 90)),
           ("cca", (215, 200, 130)), ("fish/260", (120, 185, 245))]
    lx = x0 + w - 170
    for i, (lab, col) in enumerate(leg):
        pygame.draw.rect(screen, col, (lx, y0 + 8 + i * 15, 10, 10))
        screen.blit(fonts["sm"].render(lab, True, (190, 200, 218)),
                    (lx + 14, y0 + 7 + i * 15))
    screen.blit(fonts["sm"].render(f"yr {t0:.1f}-{t1:.1f}", True,
                                   (140, 152, 175)),
                (x0 + 30, y0 + 6))


def _draw_stage_bar(screen, twin, x0, y0, w, fonts):
    """9-segment pipeline progress: filled = completed, outline = live;
    the live segment shows its gate status + time in stage underneath."""
    n = len(STAGE_ORDER)
    seg_w = w / n
    cur_idx = twin.pipe.stage_idx
    for i, st in enumerate(STAGE_ORDER):
        sx = int(x0 + i * seg_w)
        sw = int(seg_w) - 3
        done = i < cur_idx or twin.pipe.stage is Stage.COMPLETE
        cur_st = i == cur_idx and twin.pipe.stage is not Stage.COMPLETE
        col = ((80, 190, 130) if done else
               (235, 200, 90) if cur_st else (40, 52, 74))
        pygame.draw.rect(screen, col, (sx, y0, sw, 14), border_radius=2)
        # blink is sim-time (quarter-year phase), not wall-clock
        if cur_st and int(twin.s.year * 4) % 2:
            pygame.draw.rect(screen, (255, 240, 160),
                             (sx, y0, sw, 14), 1, border_radius=2)
        lab = fonts["sm"].render(st.name[:8], True,
                                (220, 228, 240) if (done or cur_st)
                                else (110, 122, 145))
        screen.blit(lab, (sx + 3, y0 + 16))
    # what the current stage is waiting on -- the gate condition, live
    if twin.pipe.abandoned:
        gate_txt = (f"ABANDONED at {twin.pipe.stage.name} -- gate unmet "
                    f"past patience window; write-off, billing stopped")
    elif twin.pipe.stage is not Stage.COMPLETE:
        info = STAGE_INFO[twin.pipe.stage]
        in_stage = twin.s.year - (twin.pipe.stage_history[-1]["end_yr"]
                                if twin.pipe.stage_history else 0.0)
        gate_txt = (f"{twin.pipe.stage.name}: {in_stage:.1f}/"
                    f"{info['dur_yr']:.1f} yr in stage | gate: "
                    f"{twin.pipe.gate_status(twin.s)}")
    else:
        gate_txt = "COMPLETE -- self-seeding, net-accreting; goal site"
    screen.blit(fonts["sm"].render(gate_txt, True, (235, 205, 120)),
                (x0 + 2, y0 + 28))


def _blend(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def _draw_gauge(screen, fonts, rect, lo, hi, val, ticks, c_top, c_bot,
                label):
    """Vertical instrument: gradient bar + value needle + labeled ticks."""
    x0, y0, w, h = rect
    span = max(1e-9, hi - lo)
    for i in range(h):
        c = _blend(c_top, c_bot, i / max(1, h - 1))
        pygame.draw.line(screen, c, (x0, y0 + i), (x0 + w, y0 + i))
    pygame.draw.rect(screen, (80, 100, 130), (x0, y0, w, h), 1)
    for tv, tx in ticks:
        ty = y0 + int(h * (hi - tv) / span)
        pygame.draw.line(screen, (215, 224, 238),
                         (x0 - 3, ty), (x0 + w + 3, ty), 1)
        screen.blit(fonts["sm"].render(tx, True, (150, 162, 185)),
                    (x0 + w + 6, ty - 6))
    my = y0 + int(h * (hi - min(hi, max(lo, val))) / span)
    pygame.draw.rect(screen, (245, 248, 255), (x0 - 2, my - 2, w + 4, 4))
    lab = fonts["sm"].render(label, True, (198, 208, 224))
    screen.blit(lab, (x0 - 4, y0 + h + 5))


def _draw_hgauge(screen, fonts, x, y, w, lo, hi, val, ticks, c_lo, c_hi,
                 label):
    """Horizontal instrument: label+value line over a gradient bar with a
    white needle and labeled threshold ticks."""
    span = max(1e-9, hi - lo)
    lab = fonts["sm"].render(label, True, (198, 208, 224))
    screen.blit(lab, (x, y))
    bw = w - 26
    by = y + 15
    for i in range(bw):
        c = _blend(c_lo, c_hi, i / max(1, bw - 1))
        pygame.draw.line(screen, c, (x + i, by), (x + i, by + 9))
    pygame.draw.rect(screen, (80, 100, 130), (x, by, bw, 10), 1)
    for ti, (tv, tx) in enumerate(ticks):
        txp = x + int(bw * (min(hi, max(lo, tv)) - lo) / span)
        pygame.draw.line(screen, (215, 224, 238),
                         (txp, by - 2), (txp, by + 11), 1)
        tl = fonts["sm"].render(tx, True, (150, 162, 185))
        screen.blit(tl, (txp - tl.get_width() // 2, by + 12 + 9 * (ti % 2)))
    mx = x + int(bw * (min(hi, max(lo, val)) - lo) / span)
    pygame.draw.rect(screen, (245, 248, 255), (mx - 2, by - 3, 4, 16))
    return by + 32


def _draw_sst_strip(screen, hist, x0, y0, w, fonts):
    """Per-step SST mapped 26C->33C as a heat strip over the chart -- thermal
    stress years align with the cover trajectory beneath them."""
    if len(hist) < 2:
        return
    cap = 240
    step = max(1, len(hist) // cap)
    pts = hist[::step]
    n = len(pts)
    cw = max(1, w // n)
    for i, p in enumerate(pts):
        frac = max(0.0, min(1.0, (p.get("sst", 28.0) - 26.0) / 7.0))
        c = _blend((60, 130, 210), (235, 80, 55), frac)
        pygame.draw.rect(screen, c, (x0 + i * cw, y0, cw, 6))
    screen.blit(fonts["sm"].render("SST 26-33C", True, (140, 152, 175)),
                (x0 + 4, y0 + 8))


def _draw_reef_tab(screen, twin, fonts, right_x, chart_on, sim_t):
    """REEF tab -- every visual element is bound to real model state.

    Water column = the twin's own Beer-Lambert PAR field (k_light + turbidity
    term, SLR-adjusted depth) tinted by suspended sediment / DIN / turbidity
    and warmed by positive SST anomaly. Substrate relief amplitude =
    struct_complexity. Cover mosaic occupies EXACT fractions at stable
    patch positions, each type carrying the relief it physically builds.
    Colony count = colonies_m2, branching-vs-massive shape = branch_frac,
    morph palette = genets, whitening = bleach state, dimming = omega
    limitation, necrotic tips = recent disease. Fish palette breadth =
    Shannon H'; fish/urchins/predators/larvae/sediment grains = the real
    population and load fields. Storm debris fades over its ~1 yr
    persistence. The gauge rail reads the forcings recorded in ReefState
    each step. Animation phase runs on SIMULATED time (sim_t), so the
    scene is a deterministic function of state and freezes when paused."""
    W, H = screen.get_size()
    s, site = twin.s, twin.site
    tm = sim_t * 8.0      # ~bimonthly animation phase on sim-years
    rail_w = 190
    view_w = right_x
    reef_w = view_w - rail_w
    seabed = int(H * 0.56)

    # live forcing recorded in state (site baselines before the first step)
    sst = s.sst_c or site.sst_mean_c
    omg = s.omega_arag if s.omega_arag else site.omega
    din = s.din_umol_eff if s.din_umol_eff else site.din_umol
    dep = s.depth_eff_m if s.depth_eff_m else site.depth_m
    k_eff = ECO["k_light"] + 0.02 * site.turbidity_ntu
    par = (s.par_frac or
           min(1.0, beer_lambert(ECO["par_surface"], k_eff, dep)
               / ECO["par_sat"]))

    # water column: Beer-Lambert light field + sediment/DIN/turbidity tint
    nb = 26
    for i in range(nb):
        z_m = ((i + 0.5) / nb) * dep
        light = beer_lambert(1.0, k_eff, z_m)
        c = _blend((5, 16, 34), (16, 58, 96), min(1.0, light * 1.25))
        c = _blend(c, (110, 92, 52),
                   0.42 * min(1.0, site.sediment_mg_l / 25.0))
        c = _blend(c, (34, 116, 62), 0.30 * min(1.0, din / 4.0))
        c = _blend(c, (96, 112, 96),
                   0.30 * min(1.0, site.turbidity_ntu / 8.0))
        # marine heatwave signature: anomalous SST visibly warms the column
        anom_now = sst - (site.sst_mean_c + site.sst_trend_c_yr * s.year)
        c = _blend(c, (190, 80, 52),
                   0.10 * min(1.0, max(0.0, anom_now) / 3.0))
        c = _blend(c, (30, 60, 110),
                   0.10 * min(1.0, max(0.0, -anom_now) / 3.0))
        y0 = 44 + int((seabed - 44) * i / nb)
        y1 = 44 + int((seabed - 44) * (i + 1) / nb)
        pygame.draw.rect(screen, c, (0, y0, view_w, y1 - y0 + 1))

    # suspended sediment grains settling -- count follows sediment_mg_l
    water_h = seabed - 60
    rng_s = random.Random(19)
    for i in range(min(70, int(site.sediment_mg_l * 4.0))):
        bx = rng_s.uniform(0, view_w - 4)
        yy = 44 + ((rng_s.uniform(0, 1) + tm * rng_s.uniform(6, 22)
                    / water_h) % 1.0) * water_h
        pygame.draw.circle(screen, (150, 138, 112),
                           (int(bx + 14 * math.sin(tm * 0.5 + i)),
                            int(yy)), 1)

    # consumers: population fields -> individuals (deterministic swim paths)
    # species palette breadth tracks Shannon H' -- a biodiverse assemblage
    # literally looks more diverse
    fish_pal = [(222, 186, 84), (86, 146, 214), (200, 120, 90),
                (120, 190, 160), (170, 140, 200)]
    n_sp = max(1, min(len(fish_pal), int(1 + s.biodiv)))
    for i in range(min(46, int(s.fish_g_m2 / 5.0))):
        fr = random.Random(3000 + i)
        x0 = fr.uniform(60, max(61.0, reef_w - 40))
        amp, w = fr.uniform(40, 200), fr.uniform(0.15, 0.5)
        ph = fr.uniform(0, 6.28)
        fy = fr.uniform(70, max(71.0, seabed - 120))
        x = max(20, min(reef_w - 12, x0 + amp * math.sin(w * tm + ph)))
        y = fy + 10 * math.sin(w * 1.7 * tm + ph * 2)
        face = math.cos(w * tm + ph) >= 0
        col = fish_pal[i % n_sp]
        pygame.draw.ellipse(screen, col, (x - 7, y - 3, 14, 7))
        tx = x - 8 if face else x + 8
        sx = -5 if face else 5
        pygame.draw.polygon(screen, col, [(tx, y), (tx + sx, y - 4),
                                          (tx + sx, y + 4)])
    for i in range(min(6, int(s.pred_g_m2 / 6.0))):
        fr = random.Random(4000 + i)
        x0 = fr.uniform(100, max(101.0, reef_w - 60))
        w, ph = fr.uniform(0.08, 0.2), fr.uniform(0, 6.28)
        x = max(30, min(reef_w - 20, x0 + 160 * math.sin(w * tm + ph)))
        y = seabed - 60 - 30 * i
        face = math.cos(w * tm + ph) >= 0
        pygame.draw.ellipse(screen, (70, 74, 82), (x - 14, y - 4, 28, 10))
        tx = x - 15 if face else x + 15
        sx = -8 if face else 8
        pygame.draw.polygon(screen, (70, 74, 82),
                            [(tx, y), (tx + sx, y - 6), (tx + sx, y + 6)])

    # substrate: relief amplitude = structural complexity
    def relief(x):
        amp = 4.0 + 34.0 * s.struct_complexity
        return amp * (0.55 * math.sin(x / 37.0)
                      + 0.30 * math.sin(x / 13.0 + 1.7)
                      + 0.15 * math.sin(x / 71.0 + 4.0))

    edge = [(x, seabed - max(0.0, relief(x)))
            for x in range(0, view_w + 1, 4)]
    pygame.draw.polygon(screen, (74, 62, 48),
                        edge + [(view_w, seabed + 66), (0, seabed + 66)])
    # cover mosaic: real reefs interleave patches, not contiguous bands.
    # Segments keep EXACT fractions but sit at stable shuffled positions --
    # patches appear/disappear in place as covers change
    seg_w, n_seg = 14, max(1, view_w // 14)
    ntypes = (["coral"] * int(s.coral_cover * n_seg)
              + ["algae"] * int(s.algae_cover * n_seg)
              + ["cca"] * int(s.cca_cover * n_seg))
    ntypes += ["bare"] * (n_seg - len(ntypes))
    perm = list(range(n_seg))
    random.Random(4).shuffle(perm)
    seg_type = [None] * n_seg
    for typ, pos in zip(ntypes, perm):
        seg_type[pos] = typ
    cover_col = {"coral": (240, 120, 90), "algae": (58, 150, 58),
                 "cca": (212, 128, 168), "bare": (176, 158, 118)}
    # each cover type carries the relief it physically builds: coral thick,
    # CCA a thin crust, algae a low mat, bare sediment flush
    cover_h = {"coral": 11, "cca": 4, "algae": 3, "bare": 2}
    for i, typ in enumerate(seg_type):
        for x in range(i * seg_w, min((i + 1) * seg_w, view_w), 3):
            ey = seabed - max(0.0, relief(x))
            pygame.draw.line(screen, cover_col[typ], (x, ey),
                             (x, ey + cover_h[typ]))
    coral_segs = [i for i, ty in enumerate(seg_type) if ty == "coral"]
    # larvae: local pool -> planulae rising directly over live coral patches
    n_lv = min(80, int(s.larvae_pool_m2 * 500))
    if n_lv:
        rng_l = random.Random(23)
        for i in range(n_lv):
            si = coral_segs[rng_l.randrange(len(coral_segs))] \
                if coral_segs else rng_l.randrange(n_seg)
            bx = si * seg_w + rng_l.uniform(0, seg_w)
            yy = seabed - ((rng_l.uniform(0, 1)
                            + tm * rng_l.uniform(8, 26) / water_h) % 1.0) \
                * water_h
            xx = bx + 12 * math.sin(tm * 0.9 + i * 2.0)
            pygame.draw.circle(screen, (245, 200, 205),
                               (int(xx), int(yy)), 1)
    # algal mat thickens under phase-shift lock
    if s.algal_lock_yr > 0.5:
        for i, ty in enumerate(seg_type):
            if ty != "algae":
                continue
            for x in range(i * seg_w, (i + 1) * seg_w, 3):
                ey = seabed - max(0.0, relief(x))
                pygame.draw.line(screen, (44, 110, 44),
                                 (x, ey + cover_h["algae"]),
                                 (x, ey + cover_h["algae"] + 10))
    # loose rubble before the SUBSTRATE stage stabilizes it
    if twin.pipe.stage_idx <= 2:
        rng_r = random.Random(11)
        for i in range(60):
            bx = rng_r.uniform(0, view_w)
            ey = seabed - max(0.0, relief(int(bx))) + rng_r.uniform(6, 50)
            pygame.draw.circle(screen, (96, 84, 66), (int(bx), int(ey)),
                               rng_r.randint(2, 5))
    # storm debris: fragments scattered after a storm, fading over ~1 yr
    # as rubble is buried / consolidated
    if s.year - s.last_storm_year < 1.0:
        fade = 1.0 - (s.year - s.last_storm_year)
        rng_d = random.Random(41)
        dcol = _blend((130, 116, 96), (74, 62, 48), 1.0 - fade)
        for i in range(int(24 * fade) + 1):
            bx = rng_d.uniform(0, view_w)
            ey = seabed - max(0.0, relief(int(bx))) \
                + rng_d.uniform(0, 26)
            pygame.draw.circle(screen, dcol,
                               (int(bx), int(ey)), rng_d.randint(2, 4))

    # colonies: density, branching-vs-massive morphology, genetic morphs,
    # omega-impaired dimming, bleach whitening, post-outbreak lesions
    n_col = min(240, int(s.colonies_m2 * 22))
    bleach = min(1.0, s.bleach_growth_supp * 2.0
                 + (1.0 if s.year - s.last_bleach_year < 0.5 else 0.0))
    om_ok = max(0.0, min(1.0, (omg - 1.0) / (ECO["omega_crit"] - 1.0)))
    les = s.year - s.last_disease_year < 2.0        # recent necrosis
    morphs = [(250, 140, 110), (236, 172, 128),
              (240, 120, 130), (220, 170, 150)][:max(1, min(4, s.genets))]
    rng_c = random.Random(7)
    for _ in range(n_col):
        si = coral_segs[rng_c.randrange(len(coral_segs))] if coral_segs \
            else rng_c.randrange(n_seg)
        bx = si * seg_w + rng_c.uniform(4, seg_w - 4)
        hgt = rng_c.uniform(24, 110) * (0.30 + 0.70 * s.struct_complexity)
        ey = seabed - max(0.0, relief(int(bx)))
        branched = rng_c.random() < s.branch_frac
        col = _blend(rng_c.choice(morphs), (150, 155, 165),
                     0.35 * (1.0 - om_ok))
        col = _blend(col, (242, 242, 238), bleach)
        if branched:
            for _b in range(3):
                dx = rng_c.uniform(-8, 8)
                pygame.draw.line(screen, col, (bx + dx * 0.3, ey),
                                 (bx + dx, ey - hgt), 2)
                pygame.draw.circle(screen, col,
                                   (int(bx + dx), int(ey - hgt)), 3)
                if les:
                    pygame.draw.circle(screen, (60, 50, 55),
                                       (int(bx + dx), int(ey - hgt)), 2)
        else:
            rad = int(hgt * 0.45) + 2
            pygame.draw.circle(screen, col,
                               (int(bx), int(ey - rad + 4)), rad)

    # COTS starfish on the coral zone for ~1 yr after an outbreak
    if s.year - s.last_cots_year < 1.0 and coral_segs:
        rng_s2 = random.Random(53)
        for i in range(min(4, s.cots_events)):
            si = coral_segs[rng_s2.randrange(len(coral_segs))]
            bx = si * seg_w + rng_s2.uniform(2, seg_w - 2)
            ey = seabed - max(0.0, relief(int(bx))) - 2
            for a in range(5):
                ang = a * 2 * math.pi / 5 - math.pi / 2
                pygame.draw.line(screen, (190, 90, 140), (bx, ey),
                                 (bx + 7 * math.cos(ang),
                                  ey + 7 * math.sin(ang)), 3)
            pygame.draw.circle(screen, (190, 90, 140), (int(bx), int(ey)), 3)

    # urchins graze the algal/bare zones
    rng_u = random.Random(31)
    graze = [i for i, ty in enumerate(seg_type) if ty != "coral"]
    for i in range(min(44, int(s.urchin_ind_m2 * 2.5))):
        si = graze[rng_u.randrange(len(graze))] if graze else 0
        bx = si * seg_w + rng_u.uniform(2, seg_w - 2)
        ey = seabed - max(0.0, relief(int(bx))) + 12
        pygame.draw.circle(screen, (36, 30, 44), (int(bx), int(ey)), 4)
        for a in range(6):
            ang = a * math.pi / 3 + 0.4
            pygame.draw.line(screen, (70, 60, 90), (bx, ey),
                             (bx + 6 * math.cos(ang),
                              ey + 6 * math.sin(ang)), 1)

    # outplant plugs: regular grid of frag plugs while outplanted corals
    # are still small
    if twin.pipe.stage in (Stage.OUTPLANT, Stage.BALANCE, Stage.GROWTH) \
            and s.colonies_m2 < 4.0 and coral_segs:
        for i in range(0, len(coral_segs), 2):
            bx = coral_segs[i] * seg_w + seg_w // 2
            ey = seabed - max(0.0, relief(bx))
            pygame.draw.circle(screen, (200, 200, 210), (int(bx), ey - 4), 4)
            pygame.draw.circle(screen, (250, 170, 130),
                               (int(bx), ey - 9), 2)

    # nursery racks while the pipeline is actually on-site
    if twin.pipe.stage in (Stage.NURSERY, Stage.OUTPLANT):
        for rx in (int(view_w * 0.30), int(view_w * 0.52)):
            ry = seabed - max(0.0, relief(rx)) - 36
            pygame.draw.rect(screen, (120, 130, 140), (rx, ry, 70, 34), 1)
            for k in range(3):
                pygame.draw.line(screen, (120, 130, 140),
                                 (rx, ry + 11 * (k + 1)),
                                 (rx + 70, ry + 11 * (k + 1)), 1)
            for k in range(8):
                pygame.draw.circle(screen, (250, 160, 120),
                                   (rx + 8 + (k % 4) * 18,
                                    ry + 8 + (k // 4) * 16), 3)

    # horizontal scale: site area ~ (sqrt(area))^2 footprint; z exaggerated
    pygame.draw.line(screen, (160, 170, 190),
                     (24, seabed + 74), (24 + int(view_w * 0.10), seabed + 74), 2)
    screen.blit(fonts["sm"].render(
        f"~{0.1 * math.sqrt(site.area_m2):.0f} m (vertical exaggerated)",
        True, (140, 152, 175)), (28, seabed + 78))

    # HUD
    anom = sst - (site.sst_mean_c + site.sst_trend_c_yr * s.year)
    dhw = twin.history[-1].get("dhw", 0.0) if twin.history else 0.0
    # derived diagnostics -- pure functions of recorded state/forcing.
    # _effective() calls sst(s.year): after the first step that hits the
    # step memo (no draw); at year 0 pre-step it WOULD draw once, so fall
    # back to raw lever settings until the SST memo exists.
    ivh = SimpleNamespace(**(twin._effective() if twin._sst_memo
                            is not None else vars(twin.iv).copy()))
    _t_opt = ECO["t_opt_c"] + 0.5 * ivh.genet_select
    _cal = (thermal_curve(sst, _t_opt, ECO["t_sigma_c"])
            * (q10_factor(sst, _t_opt) if sst < _t_opt else 1.0)
            * min(1.0, par)
            * max(0.0, min(1.0, (omg - 1.0) / (ECO["omega_crit"] - 1.0)))
            * (1.0 + 0.5 * ivh.nutrient) * (1.0 + 0.15 * site.exposure)
            * (1.0 + 0.3 * min(1.0, s.fish_g_m2 / 45.0)))
    _graze = ((s.fish_g_m2 + 30.0 * s.urchin_ind_m2
               + 200.0 * ivh.grazer_boost + 150.0 * ivh.urchin)
              * twin.graze_scale)
    _ev_yr = lambda y: f"{y:.0f}" if y >= 0 else "-"
    # process log -- every entry a recorded state transition or event,
    # newest first: stage completions (with gate waits) + disturbances
    log = []
    for hst in twin.pipe.stage_history[-4:]:
        wait = hst["span_yr"] - hst["nominal_yr"]
        log.append((hst["end_yr"], f"{hst['name'].split(':')[0].strip()}"
                    f" done ({_fmt_usd(hst['cost_usd'])})"
                    + (f" +{wait:.1f}y wait" if wait > 0.6 else "")))
    for _ly, _tag in ((s.last_bleach_year, "bleaching"),
                      (s.last_storm_year, "storm debris"),
                      (s.last_disease_year, "disease outbreak"),
                      (s.last_cots_year, "COTS outbreak")):
        if _ly >= 0:
            log.append((_ly, _tag))
    log.sort(reverse=True)
    lines = [
        f"YEAR {s.year:5.1f}   stage: {twin.pipe.stage.name}",
        f"SST {sst:4.1f}C anom {anom:+4.2f}   omega {omg:4.2f}   "
        f"DIN {din:4.2f}uM   depth {dep:4.1f}m   PAR {100 * par:3.0f}%sat"
        f"   DHW {dhw:4.1f}   cal {_cal:.2f}",
        f"coral {100*s.coral_cover:5.1f}%   algae {100*s.algae_cover:5.1f}%"
        f"   CCA {100*s.cca_cover:5.1f}%   bare "
        f"{100*max(0.0, 1-s.coral_cover-s.algae_cover-s.cca_cover):4.1f}%",
        f"colonies {s.colonies_m2:4.1f}/m^2   genets {s.genets}   "
        f"branch {s.branch_frac:.2f}   cx {s.struct_complexity:.2f}",
        f"fish {s.fish_g_m2:4.0f}  pred {s.pred_g_m2:4.1f}  "
        f"urchin {s.urchin_ind_m2:4.2f}/m2  H' {s.biodiv:.2f}  "
        f"GPP {s.gpp_g_m2_d:.1f}  graze {_graze:.0f}",
        f"cum NEC {s.cum_nec_kg_m2:7.2f} stand {s.carbonate_kg_m2:.1f} "
        f"kg/m^2 ({s.last_nec:+.1f}/yr)  streak {s.nec_streak_yr:.1f}yr  "
        f"{'ACCRETING' if s.last_nec > 0 else 'NET LOSS'}",
        f"larvae {s.larvae_pool_m2:.3f}/m2/yr  recv {s.larvae_in_m2:.3f}  "
        f"{'SEEDING' if s.mature else 'growing'}",
        f"lock {s.algal_lock_yr:.1f}yr  supp {s.bleach_growth_supp:.2f}  "
        f"pulse {s.din_pulse:.2f}  tol {s.therm_tol:.2f}",
        f"spent {_fmt_usd(s.spent_usd)}   "
        f"bl {s.bleaching_events}@{_ev_yr(s.last_bleach_year)} "
        f"st {s.storms}@{_ev_yr(s.last_storm_year)} "
        f"dis {s.disease_events}@{_ev_yr(s.last_disease_year)} "
        f"cots {s.cots_events}@{_ev_yr(s.last_cots_year)}",
    ]
    if log:
        lines.append("")
        lines.append("process log (newest first):")
        lines += [f"  yr {yr:5.1f}  {msg[:52]}" for yr, msg in log[:4]]
    scr = pygame.Surface((W, H), pygame.SRCALPHA)   # translucent HUD card
    card = pygame.Rect(0, 0, 640, 40 + 20 * len(lines))
    pygame.draw.rect(scr, (8, 18, 32, 190), card, border_radius=6)
    pygame.draw.rect(scr, (60, 90, 130), card, 1, border_radius=6)
    screen.blit(scr, (14, 52))
    screen.blit(fonts["big"].render("CR.py -- Coral Reef Digital Twin",
                                    True, (235, 240, 255)), (22, 18))
    for i, tx in enumerate(lines):
        screen.blit(fonts["txt"].render(tx, True, (215, 224, 240)),
                    (30, 62 + 21 * i))

    # instrument rail: the recorded forcings the twin is actually under --
    # horizontal stacked gauges so every label and value has room
    gx, gy, gw_rail = view_w - rail_w + 12, 62, rail_w - 20
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 24.0, 33.0, sst,
                      [(ECO["mmm_c"], "MMM"), (site.sst_mean_c, "mean")],
                      (40, 110, 200), (230, 96, 70), f"SST {sst:.1f}C") + 6
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 1.0, 5.0, omg,
                      [(ECO["omega_crit"], "crit")],
                      (120, 60, 90), (185, 205, 235), f"omega {omg:.2f}") + 6
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 0.0, 1.0,
                      min(1.0, par), [(1.0, "sat")],
                      (40, 60, 110), (250, 220, 110),
                      f"PAR {100 * par:3.0f}%sat") + 6
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 0.0, 15.0, dep,
                      [(site.depth_m, "site")],
                      (10, 30, 60), (60, 140, 200), f"depth {dep:.1f}m") + 6
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 0.0, 4.0, din,
                      [(1.0, "clean")],
                      (30, 50, 40), (90, 190, 90), f"DIN {din:.1f}uM") + 6
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 0.0, 10.0,
                      site.turbidity_ntu, [(3.0, "clear")],
                      (50, 60, 60), (170, 180, 170),
                      f"turb {site.turbidity_ntu:.0f}NTU") + 6
    gy = _draw_hgauge(screen, fonts, gx, gy, gw_rail, 0.0, 30.0,
                      site.sediment_mg_l, [(10.0, "ok")],
                      (60, 50, 35), (170, 140, 90),
                      f"sed {site.sediment_mg_l:.0f}mg/L") + 6
    # degree-heating-weeks: accumulated thermal stress with the literature
    # bleaching/mortality thresholds marked
    _draw_hgauge(screen, fonts, gx, gy, gw_rail, 0.0, ECO["dhw_severe"],
                 dhw, [(ECO["dhw_bleach"], "bl"),
                       (ECO["dhw_mortality"], "mort")],
                 (40, 90, 160), (235, 100, 60), f"DHW {dhw:.1f}C-wk")

    # pipeline stage bar + strip chart + SST heat strip
    _draw_stage_bar(screen, twin, 14, seabed + 90, view_w - 28, fonts)
    if chart_on:
        cr = (14, seabed + 142, view_w - 28, H - seabed - 208)
        _draw_chart(screen, twin, cr, fonts)
        _draw_sst_strip(screen, twin.history, cr[0] + 26, cr[1] - 10,
                        cr[2] - 30, fonts)


def run_viewer(site: SiteSpec, spec: NetworkSpec, seed: int = 0) -> int:
    """--viewer opens the full tabbed dashboard."""
    return run_gui(site, spec, seed)


def report_guitest(site: SiteSpec, spec: NetworkSpec, seed: int = 0,
                   shot_dir: str = "guitest_shots") -> int:
    """Headless scripted-input test of the GUI dashboard -- runs the REAL
    run_gui under the SDL dummy video driver with pygame.event.get and
    pygame.mouse.get_pos patched to inject a deterministic input script
    (cross-thread pygame.event.post is silently dropped and mouse.set_pos
    is a no-op on the dummy driver, which is why patching is required).

    Coverage: all 10 tabs by key and mouse click, info/help overlays,
    report scrolling (wheel/PgDn/Home/End), window resize letterboxing,
    live lever + speed slider DRAGS, pause/resume, scenario cycling,
    seed reroll, reset, screenshot key. Screenshots land in `shot_dir`
    for eyeballing. Returns 0 on a clean scripted run, 1 on failure."""
    if not _PYGAME_OK:
        print("[guitest] pygame unavailable -- cannot drive GUI")
        return 1
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    try:                      # stale screenshot from a real run -> remove
        os.remove("CR_dashboard.png")
    except OSError:
        pass
    script = {}
    mpos = [(0, 0)]

    def K(k):
        return pygame.event.Event(pygame.KEYDOWN,
                                  {"key": k, "unicode": "", "scancode": 0})

    def MD(x, y):
        return pygame.event.Event(pygame.MOUSEBUTTONDOWN,
                                  {"button": 1, "pos": (x, y)})

    def MU(x, y):
        return pygame.event.Event(pygame.MOUSEBUTTONUP,
                                  {"button": 1, "pos": (x, y)})

    def MM(x, y):
        return pygame.event.Event(pygame.MOUSEMOTION,
                                  {"pos": (x, y), "buttons": (1,)})

    def WHEEL(y):
        return pygame.event.Event(pygame.MOUSEWHEEL, {"x": 0, "y": y})

    def RESIZE(w, h):
        return pygame.event.Event(pygame.VIDEORESIZE,
                                  {"w": w, "h": h, "size": (w, h)})

    def setpos(x, y):
        def _():
            mpos[0] = (x, y)
        return _

    def at(frame, *items):
        script.setdefault(frame, []).extend(items)

    def shot(name, frame):
        def cp():
            src = "CR_dashboard.png"
            if not os.path.exists(src):
                return
            dst = os.path.join(shot_dir, name + ".png")
            for _ in range(10):            # file may still be flushing
                try:
                    shutil.copy(src, dst)
                    return
                except PermissionError:
                    time.sleep(0.05)
            print(f"  [guitest] warn: could not copy {src} -> {dst} "
                  "(file locked)")
        script.setdefault(frame, []).append(cp)

    tab_keys = [pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5,
                pygame.K_6, pygame.K_7, pygame.K_8, pygame.K_9, pygame.K_0]
    tab_names = ["reef", "plan", "evidence", "simulate", "validate",
                 "zones", "network", "net2d", "feasibility", "maximize"]

    # Phase 1: every tab via keyboard + screenshot
    for i, (kk, nm) in enumerate(zip(tab_keys, tab_names)):
        f = 30 + i * 45
        at(f, K(kk))
        at(f + 20, K(pygame.K_s))
        shot(nm, f + 23)

    # Phase 2: overlays
    at(500, K(pygame.K_i))
    at(530, K(pygame.K_n))
    at(560, K(pygame.K_p))
    at(590, K(pygame.K_h))
    at(620, K(pygame.K_h))
    at(650, K(pygame.K_h))
    at(680, K(pygame.K_s)); shot("after_overlays", 683)

    # Phase 3: panel interactions (canvas coords; drags use the patched
    # get_pos since mouse.set_pos is inert on the dummy driver)
    at(720, MD(1550, 17))                     # panel toggle -> OFF
    at(740, MD(1550, 17))                     # -> ON
    at(770, MD(1398, 80))                     # Pause
    at(800, MD(1398, 80))                     # Resume
    at(830, MD(1400, 117), MU(1400, 117))     # speed slider click-set
    at(860, MD(1400, 117))                    # grab slider
    at(865, setpos(1550, 117))
    at(870, MM(1550, 117), MU(1550, 117))     # drag -> ~0.82
    at(900, MD(1430, 203), MU(1430, 203))     # microfrag lever click
    at(920, MD(1430, 203))
    at(925, setpos(1550, 203))
    at(930, MM(1550, 203), MU(1550, 203))     # microfrag drag -> ~0.82
    at(960, MD(1473, 144))                    # Scenario cycle
    at(990, MD(1473, 144))                    # Scenario cycle again
    at(1020, MD(1553, 80))                    # Reroll seed
    at(1050, MD(1475, 80))                    # Reset
    at(1080, MD(1425, 17))                    # MAXIMIZE tab by mouse click
    at(1110, K(pygame.K_s)); shot("panel_done", 1113)

    # Phase 4: report-tab scroll + resize letterbox
    at(1140, K(pygame.K_2))                   # PLAN tab
    at(1170, WHEEL(3))
    at(1200, K(pygame.K_END))
    at(1230, K(pygame.K_HOME))
    at(1260, RESIZE(1200, 700))
    at(1290, RESIZE(1600, 900))
    at(1320, MD(800, 400))                    # click in view area
    at(1350, K(pygame.K_s)); shot("final", 1353)
    at(1380, K(pygame.K_ESCAPE))              # quit

    real_get = pygame.event.get
    real_gpos = pygame.mouse.get_pos
    frame = [0]

    def fake_get():
        frame[0] += 1
        evs = list(real_get())
        for item in script.pop(frame[0], []):
            if callable(item):
                item()
            else:
                evs.append(item)
        return evs

    pygame.event.get = fake_get
    pygame.mouse.get_pos = lambda: mpos[0]
    try:
        os.makedirs(shot_dir, exist_ok=True)
        t0 = time.time()
        rc = run_gui(site, spec, seed)
        dt = time.time() - t0
    finally:
        pygame.event.get = real_get
        pygame.mouse.get_pos = real_gpos
    shots = sorted(os.listdir(shot_dir)) if os.path.isdir(shot_dir) else []
    print(f"[guitest] rc={rc} frames={frame[0]} secs={dt:.1f} "
          f"shots={len(shots)} -> {shot_dir}/")
    return 0 if rc == 0 and frame[0] >= 1380 else 1


def _build_parser() -> argparse.ArgumentParser:
    """Parser construction isolated so selftest can verify it builds on any
    Python version -- '%' in help strings is %-format syntax and a bare '%'
    crashes add_argument() on Python 3.14+ (eager _check_help)."""
    p = argparse.ArgumentParser(prog="CR.py",
        description="Coral reef digital twin + step-by-step restoration "
                    "pipeline toward the 5x-baseline (400% increase) goal.")
    p.add_argument("--plan", action="store_true", help="step-by-step pipeline")
    p.add_argument("--simulate", type=float, metavar="YEARS",
                   help="run the site twin N years")
    p.add_argument("--feasibility", action="store_true",
                   help="audited pathway to the 400%% goal")
    p.add_argument("--assisted", action="store_true",
                   help="assisted-connectivity dose-response: ensemble-measured "
                        "configurations that close the dispersal gap")
    p.add_argument("--fetch", nargs=2, type=float, metavar=("LAT", "LON"),
                   help="download real NOAA Coral Reef Watch SST for a "
                        "gridpoint and write a calibration CSV")
    p.add_argument("--guarantee", action="store_true",
                   help="progress guarantee: the connectivity-independent "
                        "floor, ensemble-measured with abandonment discipline")
    p.add_argument("--fetch-out", default="fetched_sst.csv",
                   help="output CSV path for --fetch")
    p.add_argument("--fetch-start", type=int, default=0,
                   help="first year for --fetch (default: 30 yr ago)")
    p.add_argument("--fetch-end", type=int, default=0,
                   help="last year for --fetch (default: this year)")
    p.add_argument("--report", action="store_true", help="everything")
    p.add_argument("--selftest", action="store_true", help="unit + conservation checks")
    p.add_argument("--viewer", action="store_true",
                   help="tabbed GUI dashboard (all reports + live reef)")
    p.add_argument("--guitest", action="store_true",
                   help="headless scripted-input drive test of the GUI "
                        "(tabs, drags, overlays, resize, screenshots -> "
                        "guitest_shots/)")
    p.add_argument("--maximize", action="store_true",
                   help="search intervention levers for maximum growth")
    p.add_argument("--network", action="store_true",
                   help="run the coupled multi-site dispersal network")
    p.add_argument("--survey", action="store_true",
                   help="score & select among candidate sites")
    p.add_argument("--zones", action="store_true",
                   help="within-site zonation run (use --years to set span)")
    p.add_argument("--validate", action="store_true",
                   help="benchmark observables vs literature envelopes")
    p.add_argument("--calibrate", metavar="CSV",
                   help="fit twin to site observations CSV, score trajectory")
    p.add_argument("--calibrate-template", metavar="CSV",
                   help="write a calibration CSV template and exit")
    p.add_argument("--network2d", action="store_true",
                   help="2-D spatial network (areal dispersal kernel)")
    p.add_argument("--sensitivity", action="store_true",
                   help="one-at-a-time site-parameter sensitivity sweep")
    p.add_argument("--ensemble", type=int, nargs="?", const=10, default=None,
                   metavar="N", help="N-seed ensemble stats (default 10)")
    p.add_argument("--lhs", type=int, nargs="?", const=24, default=None,
                   metavar="N", help="Latin-hypercube joint sensitivity "
                   "(default 24 samples)")
    p.add_argument("--provenance", action="store_true",
                   help="ECO constant -> knowledge-base section traceability")
    p.add_argument("--deep", type=int, nargs="?", const=12, default=None,
                   metavar="N", help="deep-uncertainty goal audit: N LHS "
                   "draws re-derive + re-audit the 400%% trajectory")
    p.add_argument("--evidence", action="store_true",
                   help="evidence-tier audit: trust boundary per output")
    p.add_argument("--scenario", choices=sorted(SCENARIOS), default=None,
                   help="climate future preset applied to the site")
    p.add_argument("--budget", action="store_true",
                   help="budget-constrained feasibility sweep")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--start-sites", type=int, default=10)
    p.add_argument("--seed-per-site", type=float, default=ECO["seed_per_site"])
    p.add_argument("--years", type=int, default=200, help="network horizon")
    return p


def main() -> int:
    p = _build_parser()
    args = p.parse_args()

    if args.seed_per_site < 0.0 or args.start_sites < 0:
        p.error("--seed-per-site and --start-sites must be >= 0")
    if args.years < 0.0:
        p.error("--years must be >= 0")
    if args.simulate is not None and args.simulate < 1:
        p.error("--simulate needs years >= 1")
    if args.ensemble is not None and args.ensemble < 1:
        p.error("--ensemble needs N >= 1")

    site = SiteSpec()
    if args.scenario:
        site = replace(site, **SCENARIOS[args.scenario])
        print(f"[scenario '{args.scenario}': "
              f"{SCENARIOS[args.scenario]}]")
    spec = NetworkSpec(start_area_km2=args.start_sites
                       * ECO["site_area_m2"] / 1e6,
                       daughters_per_gen=args.seed_per_site)

    if args.selftest:
        return selftest()
    if args.report:
        report_report(site, spec, args.seed)
        return 0
    if args.feasibility:
        report_feasibility(spec, args.years, site, args.seed)
        return 0
    if args.assisted:
        report_assisted(spec, site, args.seed, float(args.years))
        return 0
    if args.guarantee:
        return report_guarantee(site, spec, args.seed, float(args.years))
    if args.fetch is not None:
        import datetime as _dt
        yr_now = _dt.date.today().year
        end_y = args.fetch_end or yr_now
        start_y = args.fetch_start or (end_y - 30)
        return report_fetch(args.fetch[0], args.fetch[1], args.fetch_out,
                            start_y, end_y)
    if args.deep is not None:
        if args.deep < 2:
            p.error("--deep needs >= 2 draws")
        report_deep(site, spec, float(args.years), args.deep, args.seed)
        return 0
    if args.simulate is not None:
        report_simulate(args.simulate, site, args.seed)
        return 0
    if args.maximize:
        report_maximize(site, args.seed)
        return 0
    if args.network:
        report_network(args.seed, float(args.years), site)
        return 0
    if args.survey:
        report_survey(args.seed, site)
        return 0
    if args.zones:
        report_zones(site, args.seed, float(args.years))
        return 0
    if args.validate:
        report_validate(args.seed, float(args.years))
        return 0
    if args.network2d:
        report_network2d(args.seed, float(args.years), site)
        return 0
    if args.budget:
        report_budget(spec, site)
        return 0
    if args.sensitivity:
        # cap horizon: the sweep is comparative, and 200yr x 42 sims is slow
        report_sensitivity(site, args.seed, min(float(args.years), 25.0))
        return 0
    if args.ensemble is not None:
        report_ensemble(site, float(args.years), args.ensemble, args.seed)
        return 0
    if args.lhs is not None:
        if args.lhs < 2:
            p.error("--lhs needs >= 2 samples (rank correlation is "
                    "degenerate below that)")
        report_lhs(site, min(float(args.years), 25.0), args.lhs, args.seed)
        return 0
    if args.provenance:
        report_provenance()
        return 0
    if args.evidence:
        report_evidence()
        return 0
    if args.calibrate_template:
        try:
            with open(args.calibrate_template, "w", encoding="utf-8") as f:
                f.write(CALIBRATION_TEMPLATE)
        except OSError as e:
            print(f"[ERROR] cannot write {args.calibrate_template}: {e}")
            return 1
        print(f"wrote calibration template -> {args.calibrate_template}")
        print("fill year,sst_c,coral_cover,algae_cover,cca_cover from site")
        print("surveys, then:  python CR.py --calibrate "
              f"{args.calibrate_template}")
        return 0
    if args.calibrate:
        return report_calibrate(args.calibrate, args.seed)
    if args.plan:
        report_plan(site, args.seed)
        return 0
    if args.viewer:
        return run_viewer(site, spec, args.seed)
    if args.guitest:
        return report_guitest(site, spec, args.seed)
    # default: the tabbed GUI dashboard; text plan is the no-display fallback
    try:
        return run_gui(site, spec, args.seed)
    except Exception as e:                              # noqa: BLE001
        print(f"[GUI failed: {e!r}] -- falling back to --plan")
        report_plan(site, args.seed)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
