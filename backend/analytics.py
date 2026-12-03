from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class SupplyChainImpact:
    """Quantitative logistics, financial, and environmental performance indicators."""

    distance_saved_km: float
    distance_savings_pct: float
    fuel_saved_litres: float
    co2_emissions_avoided_kg: float
    estimated_cost_saved: float
    currency: str = "$"
    baseline_comparable: bool = True
    comparability_note: str = ""
    total_fuel_litres: float = 0.0
    total_co2_kg: float = 0.0
    total_operating_cost: float = 0.0


def compute_supply_chain_impact(
    naive_distance_km: float,
    optimized_distance_km: float,
    fuel_consumption_l_per_100km: float = 10.5,
    co2_kg_per_litre: float = 2.68,
    operating_cost_per_km: float = 0.85,
    currency: str = "$",
    fixed_fleet_cost: float = 0.0,
    dropped_count: int = 0,
    multi_depot: bool = False,
    has_shipments: bool = False,
    explicit_total_cost: Optional[float] = None,
) -> SupplyChainImpact:
    """Calculate operational and carbon footprint metrics from route optimisation.

    Savings against the single-vehicle sequential baseline are reported as zero when
    stops are dropped or topology differs fundamentally (multi-depot or paired shipments)
    so unserved orders are never misrepresented as efficiency gains.
    """
    total_fuel = (optimized_distance_km / 100.0) * fuel_consumption_l_per_100km
    total_co2 = total_fuel * co2_kg_per_litre
    total_cost = (
        explicit_total_cost
        if explicit_total_cost is not None
        else optimized_distance_km * operating_cost_per_km + max(0.0, fixed_fleet_cost)
    )

    reasons = []
    if dropped_count > 0:
        reasons.append(f"{dropped_count} unassigned stop(s)")
    if multi_depot:
        reasons.append("multi-depot dispatch")
    if has_shipments:
        reasons.append("paired pickup-delivery precedence")

    comparable = len(reasons) == 0
    note = (
        ""
        if comparable
        else "Sequential single-depot baseline is not directly comparable due to "
        + ", ".join(reasons)
        + "."
    )

    if dropped_count > 0 or multi_depot or has_shipments:
        distance_saved = 0.0
        savings_pct = 0.0
    else:
        distance_saved = max(0.0, naive_distance_km - optimized_distance_km)
        savings_pct = (
            (distance_saved / naive_distance_km * 100.0)
            if naive_distance_km > 0.0
            else 0.0
        )

    fuel_saved = (distance_saved / 100.0) * fuel_consumption_l_per_100km
    co2_avoided = fuel_saved * co2_kg_per_litre
    cost_saved = distance_saved * operating_cost_per_km

    return SupplyChainImpact(
        distance_saved_km=round(distance_saved, 2),
        distance_savings_pct=round(savings_pct, 2),
        fuel_saved_litres=round(fuel_saved, 2),
        co2_emissions_avoided_kg=round(co2_avoided, 2),
        estimated_cost_saved=round(cost_saved, 2),
        currency=currency,
        baseline_comparable=comparable,
        comparability_note=note,
        total_fuel_litres=round(total_fuel, 2),
        total_co2_kg=round(total_co2, 2),
        total_operating_cost=round(total_cost, 2),
    )
