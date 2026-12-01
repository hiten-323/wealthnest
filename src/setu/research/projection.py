"""Scenario projections. Every path is labelled SCENARIO.

Nothing here is a forecast of a strategy that passed the gate. No strategy has.
Taxes follow the Income-tax Act sections cited in the regulatory note:
section 111A at 20% for short-term equity gains on transfers on or after 23 July 2024,
section 112A at 12.5% on long-term gains above ₹1,25,000. This is a model, not tax advice.
Inflation is an input, not a published print.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

MILESTONES = (100_000.0, 1_000_000.0, 10_000_000.0, 100_000_000.0, 1_000_000_000.0)
MILESTONE_NAMES = ("1L", "10L", "1Cr", "10Cr", "100Cr")
# Measured liquid-fund validation net, 2016–2021, from the strategy gate. Not a forecast.
MEASURED_LIQUID_VALIDATION_NET = 0.175199
LIQUID_YEARS = 6.0
STCG_RATE = 0.20
LTCG_RATE = 0.125
LTCG_EXEMPT = 125_000.0


@dataclass(frozen=True)
class Scenario:
    name: str
    annual_return: float
    annual_vol: float
    inflation: float
    monthly_contribution: float
    tax_mode: str
    paths: int = 400
    years: int = 40
    seed: int = 22


def liquid_annualised() -> float:
    """Compound rate that matches the measured six-year liquid net. Not a projection."""
    return (1.0 + MEASURED_LIQUID_VALIDATION_NET) ** (1.0 / LIQUID_YEARS) - 1.0


def project_scenario(scenario: Scenario, start: float = 500.0) -> dict:
    if scenario.tax_mode not in {"annual_stcg", "buy_and_hold"}:
        raise ValueError("tax_mode must be annual_stcg or buy_and_hold")
    if scenario.years < 1 or scenario.paths < 1:
        raise ValueError("years and paths must be positive")
    rng = np.random.default_rng(scenario.seed)
    draws = rng.standard_normal((scenario.paths, scenario.years))
    hits = {name: [] for name in MILESTONE_NAMES}
    terminal_nominal = []
    terminal_real = []
    for path in range(scenario.paths):
        wealth = start
        contributed = 0.0
        first_hit = {name: None for name in MILESTONE_NAMES}
        for year in range(1, scenario.years + 1):
            shock = 0.0 if scenario.annual_vol == 0 else scenario.annual_vol * float(draws[path, year - 1])
            growth = max(-0.95, scenario.annual_return + shock)
            before = wealth
            wealth = wealth * (1.0 + growth)
            if scenario.tax_mode == "annual_stcg":
                gain = wealth - before
                if gain > 0:
                    wealth -= gain * STCG_RATE
            added = scenario.monthly_contribution * 12.0
            wealth += added
            contributed += added
            for amount, name in zip(MILESTONES, MILESTONE_NAMES, strict=True):
                if first_hit[name] is None and wealth >= amount:
                    first_hit[name] = year
        if scenario.tax_mode == "buy_and_hold":
            gain = wealth - start - contributed
            taxable = max(0.0, gain - LTCG_EXEMPT)
            wealth -= taxable * LTCG_RATE
        real = wealth / ((1.0 + scenario.inflation) ** scenario.years)
        terminal_nominal.append(wealth)
        terminal_real.append(real)
        for name in MILESTONE_NAMES:
            hits[name].append(first_hit[name])
    reached = {}
    for name in MILESTONE_NAMES:
        years_hit = [item for item in hits[name] if item is not None]
        reached[name] = {
            "paths_reached": len(years_hit),
            "fraction_reached": len(years_hit) / scenario.paths,
            "median_years": None if not years_hit else float(np.median(years_hit)),
        }
    return {
        "label": "SCENARIO",
        "name": scenario.name,
        "start": start,
        "annual_return_assumption": scenario.annual_return,
        "annual_vol_assumption": scenario.annual_vol,
        "inflation_assumption": scenario.inflation,
        "monthly_contribution": scenario.monthly_contribution,
        "tax_mode": scenario.tax_mode,
        "paths": scenario.paths,
        "horizon_years": scenario.years,
        "seed": scenario.seed,
        "median_terminal_nominal": float(np.median(terminal_nominal)),
        "median_terminal_real": float(np.median(terminal_real)),
        "milestones": reached,
        "note": "Scenario, not a forecast and not evidence that a stock rule will earn this return.",
    }


def default_scenarios() -> tuple[Scenario, ...]:
    liquid = liquid_annualised()
    return (
        Scenario("flat_cash", 0.0, 0.0, 0.04, 0.0, "buy_and_hold"),
        Scenario("contribute_2000_monthly", 0.0, 0.0, 0.04, 2000.0, "buy_and_hold"),
        Scenario("assumed_8pct", 0.08, 0.15, 0.04, 0.0, "annual_stcg"),
        Scenario("repeat_measured_liquid_yield", liquid, 0.0, 0.04, 0.0, "buy_and_hold"),
    )
