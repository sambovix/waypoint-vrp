import pytest
from backend.solver import solve_vrp, compute_naive_distance, VRPSolution


def test_solve_vrp_feasible_instance() -> None:
    locations = [
        (36.7538, 3.0588),  # Depot
        (36.7650, 3.0470),  # D1
        (36.7430, 3.0730),  # D2
        (36.7270, 3.0850),  # D3
    ]
    demands = [0, 10, 15, 12]
    vehicle_capacities = [30, 30]

    solution = solve_vrp(
        locations=locations,
        demands=demands,
        vehicle_capacities=vehicle_capacities,
        time_limit_seconds=5,
        allow_drops=True,
    )

    assert isinstance(solution, VRPSolution)
    assert solution.total_distance > 0
    assert len(solution.routes) == 2
    assert solution.dropped_nodes == []

    # Check that each non-empty route starts and ends at depot (0)
    visited_stops = set()
    for route in solution.routes:
        if len(route) > 2:
            assert route[0] == 0
            assert route[-1] == 0
            for node in route[1:-1]:
                visited_stops.add(node)

    assert visited_stops == {1, 2, 3}


def test_solve_vrp_capacity_drops_when_insufficient() -> None:
    locations = [
        (36.7538, 3.0588),  # Depot
        (36.7650, 3.0470),  # D1
        (36.7430, 3.0730),  # D2
    ]
    demands = [0, 50, 50]
    # Total demand = 100, but only 1 vehicle with capacity 30
    vehicle_capacities = [30]

    solution = solve_vrp(
        locations=locations,
        demands=demands,
        vehicle_capacities=vehicle_capacities,
        time_limit_seconds=5,
        allow_drops=True,
    )

    assert len(solution.dropped_nodes) >= 1


def test_compute_naive_distance() -> None:
    locations = [
        (36.7538, 3.0588),
        (36.7650, 3.0470),
        (36.7430, 3.0730),
    ]
    total_dist, order = compute_naive_distance(locations, depot_index=0)

    assert total_dist > 0
    assert order == [0, 1, 2, 0]
