from backend.analytics import compute_supply_chain_impact


def test_compute_supply_chain_impact_positive_savings() -> None:
    impact = compute_supply_chain_impact(
        naive_distance_km=200.0,
        optimized_distance_km=100.0,
        fuel_consumption_l_per_100km=10.0,
        co2_kg_per_litre=2.68,
        operating_cost_per_km=1.20,
    )

    assert impact.baseline_comparable is True
    assert impact.distance_saved_km == 100.0
    assert impact.distance_savings_pct == 50.0
    assert impact.fuel_saved_litres == 10.0
    assert impact.co2_emissions_avoided_kg == 26.8
    assert impact.estimated_cost_saved == 120.0
    assert impact.total_fuel_litres == 10.0
    assert impact.total_co2_kg == 26.8
    assert impact.total_operating_cost == 120.0


def test_compute_supply_chain_impact_zero_or_negative_diff() -> None:
    impact = compute_supply_chain_impact(
        naive_distance_km=100.0,
        optimized_distance_km=120.0,
    )

    assert impact.distance_saved_km == 0.0
    assert impact.distance_savings_pct == 0.0
    assert impact.fuel_saved_litres == 0.0
    assert impact.co2_emissions_avoided_kg == 0.0
    assert impact.estimated_cost_saved == 0.0


def test_compute_supply_chain_impact_non_comparable_disables_fake_savings() -> None:
    impact = compute_supply_chain_impact(
        naive_distance_km=300.0,
        optimized_distance_km=100.0,
        currency="EUR",
        dropped_count=2,
        explicit_total_cost=145.5,
    )

    assert impact.baseline_comparable is False
    assert "2 unassigned stop" in impact.comparability_note
    assert impact.distance_saved_km == 0.0
    assert impact.co2_emissions_avoided_kg == 0.0
    assert impact.currency == "EUR"
    assert impact.total_operating_cost == 145.5

