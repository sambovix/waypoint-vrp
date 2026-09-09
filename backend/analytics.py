from dataclasses import dataclass


@dataclass
class SupplyChainImpact:
    """Quantitative logistics, financial, and environmental performance indicators."""

    distance_saved_km: float
    distance_savings_pct: float
    fuel_saved_litres: float
    co2_emissions_avoided_kg: float
    estimated_cost_saved: float


def compute_supply_chain_impact(
    naive_distance_km: float,
    optimized_distance_km: float,
    fuel_consumption_l_per_100km: float = 10.5,
    co2_kg_per_litre: float = 2.68,
    operating_cost_per_km: float = 0.85,
) -> SupplyChainImpact:
    """Calculate operational and carbon footprint savings from route optimisation.

    Parameters
    ----------
    naive_distance_km:
        Baseline distance (sequential dispatching order).
    optimized_distance_km:
        Optimised multi-vehicle distance computed by OR-Tools.
    fuel_consumption_l_per_100km:
        Average fleet fuel consumption (standard 10.5 L/100km for light commercial vehicles).
    co2_kg_per_litre:
        GHG emission factor for commercial diesel (standard 2.68 kg CO2/L as per GHG Protocol).
    operating_cost_per_km:
        Estimated marginal vehicle operational cost including fuel, maintenance, and driver time.

    Returns
    -------
    SupplyChainImpact containing distance, fuel, CO2, and financial metrics.
    """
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
    )
