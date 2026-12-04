from __future__ import annotations

from backend.data_loader import DeliveryData
from backend.models import (
    DeliveryJob,
    LocationPoint,
    RoutingProblem,
    ShipmentPair,
    ShipmentStep,
    TimeWindow,
    VehicleSpec,
)
from backend.solver import solve_routing
from frontend.components.export_view import build_standalone_map_html
from frontend.components.map_view import (
    EXPORT_TILE_ATTR,
    EXPORT_TILE_URL,
    build_optimized_map,
    build_preview_map,
)
from frontend.components.state import (
    compute_inputs_signature,
    convert_currency,
    detect_countries,
    filter_by_country,
    format_clock,
    format_money,
    resolve_display_clock_offset,
)


def _sample_locations() -> list[LocationPoint]:
    return [
        LocationPoint(latitude=36.7538, longitude=3.0588, label="Depot A"),
        LocationPoint(latitude=36.7150, longitude=3.1200, label="Depot B"),
        LocationPoint(latitude=36.7650, longitude=3.0470, label="Stop 1"),
        LocationPoint(latitude=36.7430, longitude=3.0730, label="Stop 2"),
        LocationPoint(latitude=36.7270, longitude=3.0950, label="Stop 3"),
    ]


def test_tsp_closed_and_open_trip() -> None:
    locs = _sample_locations()[:4]
    jobs = [
        DeliveryJob(id=f"J{i}", location_index=i, deliveries=[500])
        for i in (1, 2, 3)
    ]

    closed = solve_routing(
        RoutingProblem(
            variant="tsp",
            locations=locs,
            vehicles=[VehicleSpec(id="T1", capacities=[10], start_index=0, end_index=0)],
            jobs=jobs,
            time_limit_seconds=1,
        )
    )
    opened = solve_routing(
        RoutingProblem(
            variant="tsp",
            locations=locs,
            vehicles=[VehicleSpec(id="T1", capacities=[10], start_index=0, end_index=None)],
            jobs=jobs,
            time_limit_seconds=1,
        )
    )

    assert closed.variant_resolved == "tsp"
    assert closed.dropped_ids == []
    assert [s.kind for s in closed.routes[0].stops][-1] == "end"

    assert opened.variant_resolved == "tsp"
    assert opened.dropped_ids == []
    assert all(s.kind != "end" for s in opened.routes[0].stops)
    assert opened.total_distance_m <= closed.total_distance_m


def test_vrptw_dual_windows_breaks_and_soft_lateness() -> None:
    locs = _sample_locations()[:3]
    hard_res = solve_routing(
        RoutingProblem(
            locations=locs,
            vehicles=[
                VehicleSpec(
                    id="V1",
                    capacities=[50],
                    time_window=TimeWindow(start_seconds=28_800, end_seconds=64_800),
                )
            ],
            jobs=[
                DeliveryJob(
                    id="J1",
                    location_index=1,
                    deliveries=[10],
                    service_seconds=600,
                    time_windows=[
                        TimeWindow(start_seconds=32_400, end_seconds=34_200),
                        TimeWindow(start_seconds=50_400, end_seconds=54_000),
                    ],
                ),
                DeliveryJob(
                    id="J2",
                    location_index=2,
                    deliveries=[10],
                    service_seconds=600,
                    time_windows=[TimeWindow(start_seconds=50_400, end_seconds=54_000)],
                ),
            ],
            time_limit_seconds=1,
        )
    )

    assert hard_res.variant_resolved == "vrptw"
    assert hard_res.dropped_ids == []
    for stop in hard_res.routes[0].stops:
        service_start = stop.arrival_seconds + stop.wait_seconds
        if stop.entity_id == "J1":
            assert (32_400 <= service_start <= 34_200) or (50_400 <= service_start <= 54_000)
        elif stop.entity_id == "J2":
            assert 50_400 <= service_start <= 54_000

    # Soft upper time window tracks lateness rather than dropping the late job.
    soft_res = solve_routing(
        RoutingProblem(
            locations=locs,
            vehicles=[
                VehicleSpec(
                    id="V1",
                    capacities=[50],
                    time_window=TimeWindow(start_seconds=36_000, end_seconds=64_800),
                )
            ],
            jobs=[
                DeliveryJob(
                    id="LateJob",
                    location_index=1,
                    deliveries=[10],
                    time_windows=[TimeWindow(start_seconds=28_800, end_seconds=32_400)],
                )
            ],
            soft_time_window_penalty=10,
            time_limit_seconds=1,
        )
    )
    assert soft_res.dropped_ids == []
    late_stop = next(s for s in soft_res.routes[0].stops if s.entity_id == "LateJob")
    assert late_stop.lateness_seconds > 0


def test_mdhvrptw_multi_depot_skills_and_fixed_cost() -> None:
    locs = _sample_locations()
    res = solve_routing(
        RoutingProblem(
            locations=locs,
            vehicles=[
                VehicleSpec(
                    id="NorthCold",
                    capacities=[40, 20],
                    start_index=0,
                    end_index=0,
                    skills=["cold"],
                    fixed_cost=20.0,
                    cost_per_km=1.0,
                ),
                VehicleSpec(
                    id="SouthDry",
                    capacities=[40, 20],
                    start_index=1,
                    end_index=1,
                    skills=["dry"],
                    fixed_cost=100.0,
                    cost_per_km=1.0,
                ),
            ],
            jobs=[
                DeliveryJob(
                    id="J_COLD",
                    location_index=2,
                    deliveries=[10, 5],
                    pickups=[0, 0],
                    skills=["cold"],
                ),
                DeliveryJob(
                    id="J_DRY",
                    location_index=4,
                    deliveries=[10, 5],
                    pickups=[0, 0],
                    skills=["dry"],
                ),
                DeliveryJob(
                    id="J_UNMATCHED",
                    location_index=3,
                    deliveries=[5, 2],
                    pickups=[0, 0],
                    skills=["hazmat"],
                ),
            ],
            time_limit_seconds=1,
        )
    )

    assert res.variant_resolved == "mdhvrptw"
    assert res.dropped_ids == ["J_UNMATCHED"]
    assert "hazmat" in res.unassigned_reasons["J_UNMATCHED"]

    r_north = next(r for r in res.routes if r.vehicle_id == "NorthCold")
    r_south = next(r for r in res.routes if r.vehicle_id == "SouthDry")
    assert r_north.stops[0].node_index == 0 and r_north.stops[-1].node_index == 0
    assert [s.entity_id for s in r_north.stops if s.kind == "job"] == ["J_COLD"]
    assert r_south.stops[0].node_index == 1 and r_south.stops[-1].node_index == 1
    assert [s.entity_id for s in r_south.stops if s.kind == "job"] == ["J_DRY"]


def test_pdptw_precedence_co_located_and_coupled_drop() -> None:
    locs = _sample_locations()
    res = solve_routing(
        RoutingProblem(
            locations=locs,
            vehicles=[
                VehicleSpec(
                    id="Courier1",
                    capacities=[25, 10],
                    start_index=0,
                    end_index=0,
                )
            ],
            shipments=[
                ShipmentPair(
                    id="COLOCATED",
                    pickup=ShipmentStep(location_index=2),
                    delivery=ShipmentStep(location_index=2),
                    amounts=[10, 4],
                    priority=200,
                ),
                ShipmentPair(
                    id="OVERWEIGHT",
                    pickup=ShipmentStep(location_index=3),
                    delivery=ShipmentStep(location_index=4),
                    amounts=[50, 2],
                    priority=100,
                ),
            ],
            time_limit_seconds=1,
        )
    )

    assert res.variant_resolved == "pdptw"
    assert res.dropped_ids == ["OVERWEIGHT"]
    events = [(s.kind, s.entity_id, s.cumulative_loads) for s in res.routes[0].stops]
    assert events == [
        ("start", "Depot A", [0, 0]),
        ("pickup", "COLOCATED", [10, 4]),
        ("delivery", "COLOCATED", [0, 0]),
        ("end", "Depot A", [0, 0]),
    ]


def test_frontend_helpers_and_xss_escaping() -> None:
    data = DeliveryData(
        ids=["D0", "<script>alert(1)</script>"],
        locations=[(36.75, 3.05), (36.76, 3.06)],
        demands=[0, 10],
        addresses=["Depot <img src=x onerror=alert(1)>", "Client <script>x</script>"],
        countries=["Algeria", "Algeria"],
    )
    assert detect_countries(data) == ["Algeria"]
    assert filter_by_country(data, "algeria") == [0, 1]

    sig_a = compute_inputs_signature({"cap": 20, "indices": [0, 1]})
    sig_b = compute_inputs_signature({"cap": 30, "indices": [0, 1]})
    assert sig_a != sig_b

    res = solve_routing(
        RoutingProblem(
            locations=[LocationPoint(latitude=36.75, longitude=3.05), LocationPoint(latitude=36.76, longitude=3.06)],
            vehicles=[VehicleSpec(id="V1", capacities=[20])],
            jobs=[DeliveryJob(id=data.ids[1], location_index=1, deliveries=[10])],
            time_limit_seconds=1,
        )
    )
    fmap = build_optimized_map(
        locations=data.locations,
        addresses=data.addresses,
        ids=data.ids,
        result=res,
        depot_indices=[0],
        demands=data.demands,
    )
    live_rendered = fmap.get_root().render()
    assert "<script>alert(1)</script>" not in live_rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in live_rendered
    assert "cartocdn.com" not in live_rendered

    export_fmap = build_optimized_map(
        locations=data.locations,
        addresses=data.addresses,
        ids=data.ids,
        result=res,
        depot_indices=[0],
        demands=data.demands,
        tiles=EXPORT_TILE_URL,
        attr=EXPORT_TILE_ATTR,
    )
    export_html = build_standalone_map_html(export_fmap).decode("utf-8")
    assert "server.arcgisonline.com" in export_html
    assert "cartocdn.com" not in export_html
    assert "tile.openstreetmap.org" not in export_html

    preview = build_preview_map(
        locations=data.locations,
        addresses=data.addresses,
        ids=data.ids,
        depot_indices=[0],
        demands=data.demands,
    )
    assert "<script>alert(1)</script>" not in preview.get_root().render()
    assert resolve_display_clock_offset(res.routes, has_explicit_tw=False, default_start_seconds=28_800) == 28_800
    assert resolve_display_clock_offset(res.routes, has_explicit_tw=True, default_start_seconds=28_800) == 0
    assert format_clock(600, offset_seconds=28_800) == "08:10"
    assert round(convert_currency(0.85, "$", "DZD"), 2) == 114.75
    assert round(convert_currency(100.0, "€", "DZD"), 2) == round(100.0 / 0.92 * 135.0, 2)
    assert format_money(114.75, "DZD") == "114.75 DZD"
    assert format_money(12.5, "€") == "€12.50"

