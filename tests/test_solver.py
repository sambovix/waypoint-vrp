import pytest

from backend.solver import (
    VRPSolution,
    VRPSolverError,
    compute_naive_distance,
    solve_vrp,
)


def test_solve_vrp_feasible_instance() -> None:
    locations = [
        (36.7538, 3.0588),
        (36.7650, 3.0470),
        (36.7430, 3.0730),
        (36.7270, 3.0850),
    ]
    demands = [0, 10, 15, 12]
    vehicle_capacities = [30, 30]

    solution = solve_vrp(
        locations=locations,
        demands=demands,
        vehicle_capacities=vehicle_capacities,
        time_limit_seconds=1,
        allow_drops=True,
    )

    assert isinstance(solution, VRPSolution)
    assert solution.total_distance > 0
    assert len(solution.routes) == 2
    assert solution.dropped_nodes == []

    visited_stops = set()
    for v_idx, route in enumerate(solution.routes):
        if len(route) > 2:
            assert route[0] == 0
            assert route[-1] == 0
            assert sum(demands[n] for n in route) <= vehicle_capacities[v_idx]
            for node in route[1:-1]:
                visited_stops.add(node)

    assert visited_stops == {1, 2, 3}


def test_solve_vrp_capacity_drops_when_insufficient() -> None:
    locations = [
        (36.7538, 3.0588),
        (36.7650, 3.0470),
        (36.7430, 3.0730),
    ]
    demands = [0, 50, 50]
    vehicle_capacities = [30]

    solution = solve_vrp(
        locations=locations,
        demands=demands,
        vehicle_capacities=vehicle_capacities,
        time_limit_seconds=1,
        allow_drops=True,
    )

    assert len(solution.dropped_nodes) >= 1


def test_solve_vrp_nonzero_depot_drops_overweight_node_zero() -> None:
    locations = [
        (36.7650, 3.0470),  # node 0: overweight customer
        (36.7538, 3.0588),  # node 1: depot
        (36.7430, 3.0730),  # node 2: feasible customer
    ]
    demands = [50, 0, 10]

    solution = solve_vrp(
        locations=locations,
        demands=demands,
        vehicle_capacities=[30],
        depot_index=1,
        time_limit_seconds=1,
        allow_drops=True,
    )

    assert solution.dropped_nodes == [0]
    assert solution.routes == [[1, 2, 1]]


def test_solve_vrp_input_validation_prevents_native_crash() -> None:
    locs = [(36.7538, 3.0588), (36.7650, 3.0470)]

    with pytest.raises(VRPSolverError, match="At least one vehicle"):
        solve_vrp(locs, [0, 5], [])

    with pytest.raises(VRPSolverError, match="non-negative"):
        solve_vrp(locs, [0, -2], [20])

    with pytest.raises(VRPSolverError, match="Depot node 0 demand must be 0"):
        solve_vrp(locs, [5, 5], [20])

    with pytest.raises(VRPSolverError, match="out of range"):
        solve_vrp(locs, [0, 5], [20], depot_index=5)


def test_solve_vrp_single_location_trivial() -> None:
    solution = solve_vrp([(36.7538, 3.0588)], [0], [50, 50], time_limit_seconds=1)
    assert solution.total_distance == 0
    assert solution.routes == [[0, 0], [0, 0]]
    assert solution.dropped_nodes == []


def test_compute_naive_distance() -> None:
    locations = [
        (36.7538, 3.0588),
        (36.7650, 3.0470),
        (36.7430, 3.0730),
    ]
    total_dist, order = compute_naive_distance(locations, depot_index=0)

    assert total_dist > 0
    assert order == [0, 1, 2, 0]

