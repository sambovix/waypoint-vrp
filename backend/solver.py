from dataclasses import dataclass
from typing import List, Tuple

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from backend.distance_matrix import build_distance_matrix


@dataclass
class VRPSolution:
    """Holds the output of a solved VRP instance."""

    routes: List[List[int]]
    route_distances: List[int]
    total_distance: int
    dropped_nodes: List[int]


class VRPSolverError(Exception):
    """Raised when the VRP solver cannot find a feasible solution."""


def _create_data_model(
    locations: List[Tuple[float, float]],
    demands: List[int],
    vehicle_capacities: List[int],
    depot_index: int,
) -> dict:
    """Package all inputs into the dict structure expected by OR-Tools."""
    distance_matrix = build_distance_matrix(locations)

    return {
        "distance_matrix": distance_matrix,
        "demands": demands,
        "vehicle_capacities": vehicle_capacities,
        "num_vehicles": len(vehicle_capacities),
        "depot": depot_index,
    }


def solve_vrp(
    locations: List[Tuple[float, float]],
    demands: List[int],
    vehicle_capacities: List[int],
    depot_index: int = 0,
    time_limit_seconds: int = 30,
    allow_drops: bool = True,
) -> VRPSolution:
    """Solve a Capacitated VRP and return the optimised routes.

    Parameters
    ----------
    locations:
        List of (lat, lon) tuples. Index 0 is the depot by default.
    demands:
        Quantity requested at each location (depot demand must be 0).
    vehicle_capacities:
        Maximum load for each vehicle.
    depot_index:
        Index of the depot in *locations*.
    time_limit_seconds:
        OR-Tools search time budget.
    allow_drops:
        If True, nodes may be dropped when constraints are infeasible
        (with a large penalty to discourage unnecessary drops).

    Returns
    -------
    VRPSolution with optimised routes, per-route distances, and any dropped nodes.
    """
    data = _create_data_model(locations, demands, vehicle_capacities, depot_index)

    manager = pywrapcp.RoutingIndexManager(
        len(data["distance_matrix"]),
        data["num_vehicles"],
        data["depot"],
    )
    routing = pywrapcp.RoutingModel(manager)

    # --- Distance callback ---------------------------------------------------
    def distance_callback(from_index: int, to_index: int) -> int:
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return data["distance_matrix"][from_node][to_node]

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    # --- Capacity constraint --------------------------------------------------
    def demand_callback(from_index: int) -> int:
        from_node = manager.IndexToNode(from_index)
        return data["demands"][from_node]

    demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_callback_index,
        0,
        data["vehicle_capacities"],
        True,
        "Capacity",
    )

    # --- Allow dropping nodes if the problem is over-constrained --------------
    if allow_drops:
        # Scale penalty dynamically based on the largest distance in the matrix
        max_dist = max(max(row) for row in data["distance_matrix"])
        penalty = max(100_000, max_dist * 100)
        for node in range(1, len(data["distance_matrix"])):
            routing.AddDisjunction([manager.NodeToIndex(node)], penalty)

    # --- Search parameters ----------------------------------------------------
    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = (
        routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    )
    search_parameters.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_parameters.time_limit.seconds = time_limit_seconds

    solution = routing.SolveWithParameters(search_parameters)

    if solution is None:
        raise VRPSolverError(
            "No feasible solution found. Check vehicle capacities and demands."
        )

    return _extract_solution(data, manager, routing, solution)


def _extract_solution(
    data: dict,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
    solution: pywrapcp.Assignment,
) -> VRPSolution:
    """Walk the OR-Tools solution object and build a VRPSolution."""
    routes: List[List[int]] = []
    route_distances: List[int] = []

    for vehicle_id in range(data["num_vehicles"]):
        route: List[int] = []
        route_distance = 0
        index = routing.Start(vehicle_id)

        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            route.append(node)
            previous_index = index
            index = solution.Value(routing.NextVar(index))
            route_distance += routing.GetArcCostForVehicle(previous_index, index, vehicle_id)

        route.append(manager.IndexToNode(index))
        routes.append(route)
        route_distances.append(route_distance)

    total_distance = sum(route_distances)

    # Identify dropped nodes
    all_visited = {node for route in routes for node in route}
    all_nodes = set(range(len(data["distance_matrix"])))
    dropped_nodes = sorted(all_nodes - all_visited)

    return VRPSolution(
        routes=routes,
        route_distances=route_distances,
        total_distance=total_distance,
        dropped_nodes=dropped_nodes,
    )


def compute_naive_distance(
    locations: List[Tuple[float, float]],
    depot_index: int = 0,
) -> Tuple[int, List[int]]:
    """Compute total distance (metres) and route sequence of a single-vehicle naive route following CSV order."""
    matrix = build_distance_matrix(locations)
    non_depot = [i for i in range(len(locations)) if i != depot_index]
    order = [depot_index] + non_depot + [depot_index]

    total = 0
    for i in range(len(order) - 1):
        total += matrix[order[i]][order[i + 1]]

    return total, order

