from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Literal, Optional, Sequence, Tuple

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from backend.distance_matrix import build_distance_matrix, build_duration_matrix
from backend.models import (
    DeliveryJob,
    LocationPoint,
    RouteSchedule,
    RouteStop,
    RoutingProblem,
    RoutingResult,
    StopKind,
    TimeWindow,
    VehicleSpec,
)

COST_SCALE = 1_000


@dataclass
class VRPSolution:
    """Output of a solved legacy CVRP instance."""

    routes: List[List[int]]
    route_distances: List[int]
    total_distance: int
    dropped_nodes: List[int]


class VRPSolverError(Exception):
    """Raised when the VRP solver receives invalid inputs or finds no solution."""


@dataclass
class _GraphNode:
    """Internal routing graph vertex decoupled from physical location index."""

    location_index: Optional[int]
    kind: Literal["depot", "open_start", "open_end", "job", "pickup", "delivery"]
    entity_id: Optional[str]
    deliveries: List[int]
    pickups: List[int]
    shipment_delta: List[int]
    service_seconds: int
    time_windows: List[TimeWindow]
    skills: FrozenSet[str]
    priority: int
    shipment_group: Optional[int] = None


@dataclass
class _RoutingGraph:
    """Expanded node table and matrices consumed by OR-Tools."""

    nodes: List[_GraphNode]
    starts: List[int]
    ends: List[int]
    distance_matrix_m: List[List[int]]
    duration_matrix_s: List[List[int]]
    job_node_indices: List[int]
    shipment_node_pairs: List[Tuple[int, int]]
    pre_dropped_reasons: Dict[str, str]


def _resolve_variant(problem: RoutingProblem) -> str:
    """Determine the effective problem class from explicit selection or active constraints."""
    if problem.variant != "auto":
        return problem.variant
    if problem.shipments:
        return "pdptw"

    endpoints = {(v.start_index, v.end_index) for v in problem.vehicles}
    has_open_trip = any(v.start_index is None or v.end_index is None for v in problem.vehicles)
    has_skills = any(v.skills for v in problem.vehicles) or any(j.skills for j in problem.jobs)
    has_heterogeneous_fleet = (
        len({tuple(v.capacities) for v in problem.vehicles}) > 1
        or len({v.fixed_cost for v in problem.vehicles}) > 1
        or len({v.cost_per_km for v in problem.vehicles}) > 1
        or len({v.speed_factor for v in problem.vehicles}) > 1
    )
    if len(endpoints) > 1 or has_open_trip or has_skills or has_heterogeneous_fleet:
        return "mdhvrptw"

    has_time_constraints = (
        any(j.time_windows or j.service_seconds > 0 for j in problem.jobs)
        or any(v.time_window is not None or v.breaks for v in problem.vehicles)
    )
    if has_time_constraints:
        return "vrptw"

    has_demands = any(
        any(qty > 0 for qty in j.deliveries) or any(qty > 0 for qty in j.pickups)
        for j in problem.jobs
    )
    if len(problem.vehicles) == 1 and not has_demands:
        return "tsp"

    return "cvrp"


def _merge_time_windows(windows: Sequence[TimeWindow]) -> List[Tuple[int, int]]:
    """Sort and coalesce overlapping time windows into disjoint intervals."""
    if not windows:
        return []
    ordered = sorted((w.start_seconds, w.end_seconds) for w in windows)
    merged: List[Tuple[int, int]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _build_routing_graph(problem: RoutingProblem) -> _RoutingGraph:
    """Map physical locations, vehicle depots, jobs, and shipments to graph vertices."""
    coords = [(loc.latitude, loc.longitude) for loc in problem.locations]
    distance_matrix_m = build_distance_matrix(coords, circuity_factor=problem.circuity_factor)
    duration_matrix_s = build_duration_matrix(
        distance_matrix_m, avg_speed_kmh=problem.avg_speed_kmh
    )
    num_metrics = len(problem.vehicles[0].capacities)
    zeros = [0] * num_metrics

    nodes: List[_GraphNode] = []
    depot_node_by_loc: Dict[int, int] = {}

    def _get_or_add_depot(loc_idx: int) -> int:
        if loc_idx not in depot_node_by_loc:
            depot_node_by_loc[loc_idx] = len(nodes)
            label = problem.locations[loc_idx].label
            nodes.append(
                _GraphNode(
                    location_index=loc_idx,
                    kind="depot",
                    entity_id=label or f"depot_{loc_idx}",
                    deliveries=list(zeros),
                    pickups=list(zeros),
                    shipment_delta=list(zeros),
                    service_seconds=0,
                    time_windows=[],
                    skills=frozenset(),
                    priority=10_000,
                )
            )
        return depot_node_by_loc[loc_idx]

    open_start_node: Optional[int] = None
    open_end_node: Optional[int] = None
    starts: List[int] = []
    ends: List[int] = []

    for vehicle in problem.vehicles:
        if vehicle.start_index is None:
            if open_start_node is None:
                open_start_node = len(nodes)
                nodes.append(
                    _GraphNode(
                        location_index=None,
                        kind="open_start",
                        entity_id=None,
                        deliveries=list(zeros),
                        pickups=list(zeros),
                        shipment_delta=list(zeros),
                        service_seconds=0,
                        time_windows=[],
                        skills=frozenset(),
                        priority=10_000,
                    )
                )
            starts.append(open_start_node)
        else:
            starts.append(_get_or_add_depot(vehicle.start_index))

        if vehicle.end_index is None:
            if open_end_node is None:
                open_end_node = len(nodes)
                nodes.append(
                    _GraphNode(
                        location_index=None,
                        kind="open_end",
                        entity_id=None,
                        deliveries=list(zeros),
                        pickups=list(zeros),
                        shipment_delta=list(zeros),
                        service_seconds=0,
                        time_windows=[],
                        skills=frozenset(),
                        priority=10_000,
                    )
                )
            ends.append(open_end_node)
        else:
            ends.append(_get_or_add_depot(vehicle.end_index))

    vehicle_skills = [frozenset(s.strip().lower() for s in v.skills if s.strip()) for v in problem.vehicles]
    pre_dropped_reasons: Dict[str, str] = {}
    job_node_indices: List[int] = []
    shipment_node_pairs: List[Tuple[int, int]] = []

    for job in problem.jobs:
        req_skills = frozenset(s.strip().lower() for s in job.skills if s.strip())
        eligible = [
            v_idx for v_idx, v_sk in enumerate(vehicle_skills) if req_skills.issubset(v_sk)
        ]
        if not eligible:
            reason = f"No vehicle matches required skills: {', '.join(sorted(req_skills))}."
            if not problem.allow_drops:
                raise VRPSolverError(f"Job '{job.id}': {reason}")
            pre_dropped_reasons[job.id] = reason
            continue

        job_node_indices.append(len(nodes))
        nodes.append(
            _GraphNode(
                location_index=job.location_index,
                kind="job",
                entity_id=job.id,
                deliveries=list(job.deliveries),
                pickups=list(job.pickups),
                shipment_delta=list(zeros),
                service_seconds=job.service_seconds,
                time_windows=list(job.time_windows),
                skills=req_skills,
                priority=job.priority,
            )
        )

    for s_idx, shipment in enumerate(problem.shipments):
        req_skills = frozenset(s.strip().lower() for s in shipment.skills if s.strip())
        eligible = [
            v_idx for v_idx, v_sk in enumerate(vehicle_skills) if req_skills.issubset(v_sk)
        ]
        if not eligible:
            reason = f"No vehicle matches required skills: {', '.join(sorted(req_skills))}."
            if not problem.allow_drops:
                raise VRPSolverError(f"Shipment '{shipment.id}': {reason}")
            pre_dropped_reasons[shipment.id] = reason
            continue

        has_cap = any(
            all(
                shipment.amounts[k] <= problem.vehicles[v_idx].capacities[k]
                for k in range(num_metrics)
            )
            for v_idx in eligible
        )
        if not has_cap:
            reason = "Shipment load exceeds capacity of all eligible vehicles."
            if not problem.allow_drops:
                raise VRPSolverError(f"Shipment '{shipment.id}': {reason}")
            pre_dropped_reasons[shipment.id] = reason
            continue

        pickup_idx = len(nodes)
        nodes.append(
            _GraphNode(
                location_index=shipment.pickup.location_index,
                kind="pickup",
                entity_id=shipment.id,
                deliveries=list(zeros),
                pickups=list(zeros),
                shipment_delta=list(shipment.amounts),
                service_seconds=shipment.pickup.service_seconds,
                time_windows=list(shipment.pickup.time_windows),
                skills=req_skills,
                priority=shipment.priority,
                shipment_group=s_idx,
            )
        )
        delivery_idx = len(nodes)
        nodes.append(
            _GraphNode(
                location_index=shipment.delivery.location_index,
                kind="delivery",
                entity_id=shipment.id,
                deliveries=list(zeros),
                pickups=list(zeros),
                shipment_delta=[-qty for qty in shipment.amounts],
                service_seconds=shipment.delivery.service_seconds,
                time_windows=list(shipment.delivery.time_windows),
                skills=req_skills,
                priority=shipment.priority,
                shipment_group=s_idx,
            )
        )
        shipment_node_pairs.append((pickup_idx, delivery_idx))

    return _RoutingGraph(
        nodes=nodes,
        starts=starts,
        ends=ends,
        distance_matrix_m=distance_matrix_m,
        duration_matrix_s=duration_matrix_s,
        job_node_indices=job_node_indices,
        shipment_node_pairs=shipment_node_pairs,
        pre_dropped_reasons=pre_dropped_reasons,
    )


def _node_distance_m(graph: _RoutingGraph, from_node: int, to_node: int) -> int:
    src = graph.nodes[from_node]
    dst = graph.nodes[to_node]
    if src.location_index is None or dst.location_index is None:
        return 0
    return graph.distance_matrix_m[src.location_index][dst.location_index]


def _node_travel_seconds(
    graph: _RoutingGraph,
    from_node: int,
    to_node: int,
    speed_factor: float = 1.0,
) -> int:
    src = graph.nodes[from_node]
    dst = graph.nodes[to_node]
    if src.location_index is None or dst.location_index is None:
        return 0
    base_seconds = graph.duration_matrix_s[src.location_index][dst.location_index]
    if speed_factor == 1.0:
        return base_seconds
    return round(base_seconds / speed_factor)


def _configure_costs(
    problem: RoutingProblem,
    graph: _RoutingGraph,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
) -> bool:
    """Register per-vehicle arc cost evaluators and optional fixed dispatch costs."""
    use_monetary_costs = any(
        v.fixed_cost > 0.0 or v.cost_per_km is not None for v in problem.vehicles
    )

    for v_idx, vehicle in enumerate(problem.vehicles):
        def _make_cost_cb(cost_per_km: Optional[float]):
            def cost_cb(from_index: int, to_index: int) -> int:
                from_node = manager.IndexToNode(from_index)
                to_node = manager.IndexToNode(to_index)
                dist_m = _node_distance_m(graph, from_node, to_node)
                if not use_monetary_costs:
                    return dist_m
                rate = cost_per_km if cost_per_km is not None else 1.0
                return round(dist_m * rate)
            return cost_cb

        cb_idx = routing.RegisterTransitCallback(_make_cost_cb(vehicle.cost_per_km))
        routing.SetArcCostEvaluatorOfVehicle(cb_idx, v_idx)
        if use_monetary_costs and vehicle.fixed_cost > 0.0:
            routing.SetFixedCostOfVehicle(round(vehicle.fixed_cost * COST_SCALE), v_idx)

    return use_monetary_costs


def _configure_time_dimension(
    problem: RoutingProblem,
    resolved_variant: str,
    graph: _RoutingGraph,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
) -> Optional[pywrapcp.RoutingDimension]:
    """Attach the temporal dimension when schedules, breaks, shifts, or shipments require timing."""
    needs_time = (
        resolved_variant in ("vrptw", "mdhvrptw", "pdptw")
        or any(node.time_windows or node.service_seconds > 0 for node in graph.nodes)
        or any(v.time_window is not None or v.breaks or v.speed_factor != 1.0 for v in problem.vehicles)
        or bool(graph.shipment_node_pairs)
    )
    if not needs_time:
        return None

    time_cbs: List[int] = []
    for vehicle in problem.vehicles:
        def _make_time_cb(speed_factor: float):
            def time_cb(from_index: int, to_index: int) -> int:
                from_node = manager.IndexToNode(from_index)
                to_node = manager.IndexToNode(to_index)
                service_s = graph.nodes[from_node].service_seconds
                travel_s = _node_travel_seconds(graph, from_node, to_node, speed_factor)
                return service_s + travel_s
            return time_cb

        time_cbs.append(routing.RegisterTransitCallback(_make_time_cb(vehicle.speed_factor)))

    routing.AddDimensionWithVehicleTransits(
        time_cbs,
        problem.horizon_seconds,
        problem.horizon_seconds,
        False,
        "Time",
    )
    time_dimension = routing.GetDimensionOrDie("Time")

    for v_idx, vehicle in enumerate(problem.vehicles):
        start_idx = routing.Start(v_idx)
        end_idx = routing.End(v_idx)
        if vehicle.time_window is not None:
            time_dimension.CumulVar(start_idx).SetRange(
                vehicle.time_window.start_seconds,
                vehicle.time_window.end_seconds,
            )
            time_dimension.CumulVar(end_idx).SetRange(
                vehicle.time_window.start_seconds,
                vehicle.time_window.end_seconds,
            )
        # Maximize start time and minimize end time to eliminate avoidable pre-route depot wait.
        routing.AddVariableMaximizedByFinalizer(time_dimension.CumulVar(start_idx))
        routing.AddVariableMinimizedByFinalizer(time_dimension.CumulVar(end_idx))

        if vehicle.breaks:
            intervals = []
            for b_idx, brk in enumerate(vehicle.breaks):
                duration = brk.end_seconds - brk.start_seconds
                if duration > 0:
                    intervals.append(
                        routing.solver().FixedDurationIntervalVar(
                            brk.start_seconds,
                            brk.start_seconds,
                            duration,
                            False,
                            f"break_v{v_idx}_{b_idx}",
                        )
                    )
            if intervals:
                visit_transits = [
                    graph.nodes[manager.IndexToNode(idx)].service_seconds
                    for idx in range(routing.Size())
                ]
                time_dimension.SetBreakIntervalsOfVehicle(intervals, v_idx, visit_transits)

    for node_idx in graph.job_node_indices + [
        pair_node for pair in graph.shipment_node_pairs for pair_node in pair
    ]:
        windows = graph.nodes[node_idx].time_windows
        if not windows:
            continue
        merged = _merge_time_windows(windows)
        routing_idx = manager.NodeToIndex(node_idx)
        cumul_var = time_dimension.CumulVar(routing_idx)
        min_start = merged[0][0]
        max_end = merged[-1][1]
        if problem.soft_time_window_penalty is not None and problem.soft_time_window_penalty > 0:
            cumul_var.SetRange(min_start, problem.horizon_seconds)
            time_dimension.SetCumulVarSoftUpperBound(
                routing_idx, max_end, problem.soft_time_window_penalty
            )
        else:
            cumul_var.SetRange(min_start, max_end)
            for w_idx in range(len(merged) - 1):
                gap_start = merged[w_idx][1] + 1
                gap_end = merged[w_idx + 1][0] - 1
                if gap_start <= gap_end:
                    cumul_var.RemoveInterval(gap_start, gap_end)

    return time_dimension


def _configure_capacity_dimensions(
    problem: RoutingProblem,
    resolved_variant: str,
    graph: _RoutingGraph,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
) -> List[Tuple[pywrapcp.RoutingDimension, bool]]:
    """Build multi-metric vehicle capacity constraints (disabled for pure TSP)."""
    if resolved_variant == "tsp":
        return []

    capacity_dimensions: List[Tuple[pywrapcp.RoutingDimension, bool]] = []
    num_vehicles = len(problem.vehicles)
    num_metrics = len(problem.vehicles[0].capacities)

    for metric_idx in range(num_metrics):
        vehicle_caps = [v.capacities[metric_idx] for v in problem.vehicles]
        has_deliveries = any(
            graph.nodes[idx].deliveries[metric_idx] > 0 for idx in graph.job_node_indices
        )
        has_pickups = any(
            graph.nodes[idx].pickups[metric_idx] > 0 for idx in graph.job_node_indices
        )
        has_shipments = any(
            graph.nodes[p].shipment_delta[metric_idx] != 0
            for p, _ in graph.shipment_node_pairs
        )

        if not (has_deliveries or has_pickups or has_shipments):
            continue

        if has_deliveries and (has_pickups or has_shipments):
            # Tie start load of the net-load dimension to total route deliveries so forward
            # unloading precedes pickups and cannot invent free start slack for shipments.
            def _make_deliv_cb(k: int):
                def deliv_cb(from_index: int) -> int:
                    return graph.nodes[manager.IndexToNode(from_index)].deliveries[k]
                return deliv_cb

            deliv_cb_idx = routing.RegisterUnaryTransitCallback(_make_deliv_cb(metric_idx))
            deliv_dim_name = f"DeliverySum_{metric_idx}"
            routing.AddDimensionWithVehicleCapacity(
                deliv_cb_idx, 0, vehicle_caps, True, deliv_dim_name
            )
            deliv_dim = routing.GetDimensionOrDie(deliv_dim_name)

            def _make_net_load_cb(k: int):
                def net_load_cb(from_index: int) -> int:
                    node = graph.nodes[manager.IndexToNode(from_index)]
                    return node.pickups[k] - node.deliveries[k] + node.shipment_delta[k]
                return net_load_cb

            load_cb_idx = routing.RegisterUnaryTransitCallback(_make_net_load_cb(metric_idx))
            load_dim_name = f"Load_{metric_idx}"
            routing.AddDimensionWithVehicleCapacity(
                load_cb_idx, 0, vehicle_caps, False, load_dim_name
            )
            load_dim = routing.GetDimensionOrDie(load_dim_name)
            for v_idx in range(num_vehicles):
                routing.solver().Add(
                    load_dim.CumulVar(routing.Start(v_idx))
                    == deliv_dim.CumulVar(routing.End(v_idx))
                )
            capacity_dimensions.append((load_dim, False))
        elif has_shipments or has_pickups:
            def _make_pickup_load_cb(k: int):
                def pickup_load_cb(from_index: int) -> int:
                    node = graph.nodes[manager.IndexToNode(from_index)]
                    return node.pickups[k] + node.shipment_delta[k]
                return pickup_load_cb

            load_cb_idx = routing.RegisterUnaryTransitCallback(_make_pickup_load_cb(metric_idx))
            load_dim_name = f"Load_{metric_idx}"
            routing.AddDimensionWithVehicleCapacity(
                load_cb_idx, 0, vehicle_caps, True, load_dim_name
            )
            capacity_dimensions.append((routing.GetDimensionOrDie(load_dim_name), False))
        else:
            def _make_forward_deliv_cb(k: int):
                def forward_deliv_cb(from_index: int) -> int:
                    return graph.nodes[manager.IndexToNode(from_index)].deliveries[k]
                return forward_deliv_cb

            load_cb_idx = routing.RegisterUnaryTransitCallback(_make_forward_deliv_cb(metric_idx))
            load_dim_name = f"Capacity_{metric_idx}"
            routing.AddDimensionWithVehicleCapacity(
                load_cb_idx, 0, vehicle_caps, True, load_dim_name
            )
            capacity_dimensions.append((routing.GetDimensionOrDie(load_dim_name), True))

    return capacity_dimensions


def _configure_skills_and_shipments(
    problem: RoutingProblem,
    graph: _RoutingGraph,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
    time_dimension: Optional[pywrapcp.RoutingDimension],
) -> None:
    """Enforce skill-to-vehicle eligibility and strict pickup-before-delivery precedence."""
    vehicle_skills = [
        frozenset(s.strip().lower() for s in v.skills if s.strip()) for v in problem.vehicles
    ]
    num_vehicles = len(problem.vehicles)

    def _restrict_vehicles(routing_idx: int, req: FrozenSet[str]) -> None:
        vehicle_var = routing.VehicleVar(routing_idx)
        for v_idx in range(num_vehicles):
            if not req.issubset(vehicle_skills[v_idx]):
                # Use RemoveValue rather than SetAllowedVehiclesForIndex to stay compatible
                # across OR-Tools SWIG wrappers while keeping -1 valid for disjunction drops.
                vehicle_var.RemoveValue(v_idx)

    for node_idx in graph.job_node_indices:
        req = graph.nodes[node_idx].skills
        if req:
            _restrict_vehicles(manager.NodeToIndex(node_idx), req)

    if not graph.shipment_node_pairs:
        return

    # VisitOrder ensures pickup strictly precedes delivery even on zero-distance co-located stops.
    def _step_cb(_from_index: int) -> int:
        return 1

    step_cb_idx = routing.RegisterUnaryTransitCallback(_step_cb)
    routing.AddDimension(
        step_cb_idx,
        0,
        len(graph.nodes) + 2,
        True,
        "VisitOrder",
    )
    order_dimension = routing.GetDimensionOrDie("VisitOrder")

    for p_node, d_node in graph.shipment_node_pairs:
        req = graph.nodes[p_node].skills
        p_idx = manager.NodeToIndex(p_node)
        d_idx = manager.NodeToIndex(d_node)
        if req:
            _restrict_vehicles(p_idx, req)
            _restrict_vehicles(d_idx, req)

        routing.AddPickupAndDelivery(p_idx, d_idx)
        routing.solver().Add(routing.VehicleVar(p_idx) == routing.VehicleVar(d_idx))
        routing.solver().Add(
            order_dimension.CumulVar(p_idx) + 1 <= order_dimension.CumulVar(d_idx)
        )
        if time_dimension is not None:
            routing.solver().Add(
                time_dimension.CumulVar(p_idx) <= time_dimension.CumulVar(d_idx)
            )
        if problem.allow_drops:
            routing.solver().Add(routing.ActiveVar(p_idx) == routing.ActiveVar(d_idx))


def _configure_disjunctions(
    problem: RoutingProblem,
    graph: _RoutingGraph,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
    use_monetary_costs: bool,
) -> None:
    """Permit controlled task exclusion weighted by priority when allow_drops is enabled."""
    if not problem.allow_drops:
        return

    max_arc_cost = max((max(row) for row in graph.distance_matrix_m), default=0)
    if use_monetary_costs:
        max_rate = max(
            (v.cost_per_km if v.cost_per_km is not None else 1.0) for v in problem.vehicles
        )
        max_arc_cost = round(max_arc_cost * max_rate)
    floor_penalty = max(100_000, max_arc_cost * 10)

    for node_idx in graph.job_node_indices:
        scaled_penalty = floor_penalty * graph.nodes[node_idx].priority
        routing.AddDisjunction([manager.NodeToIndex(node_idx)], scaled_penalty)

    for p_node, d_node in graph.shipment_node_pairs:
        scaled_penalty = floor_penalty * graph.nodes[p_node].priority
        routing.AddDisjunction([manager.NodeToIndex(p_node)], scaled_penalty)
        routing.AddDisjunction([manager.NodeToIndex(d_node)], scaled_penalty)


def _build_trivial_result(
    problem: RoutingProblem,
    resolved_variant: str,
    graph: _RoutingGraph,
) -> RoutingResult:
    """Return an empty schedule set when zero assignable tasks remain."""
    empty_routes: List[RouteSchedule] = []
    for v_idx, vehicle in enumerate(problem.vehicles):
        start_node = graph.nodes[graph.starts[v_idx]]
        end_node = graph.nodes[graph.ends[v_idx]]
        start_time = vehicle.time_window.start_seconds if vehicle.time_window else 0
        stops: List[RouteStop] = []
        if start_node.location_index is not None:
            stops.append(
                RouteStop(
                    node_index=start_node.location_index,
                    kind="start",
                    entity_id=start_node.entity_id,
                    arrival_seconds=start_time,
                    departure_seconds=start_time,
                    wait_seconds=0,
                    service_seconds=0,
                    cumulative_loads=[0] * len(vehicle.capacities),
                )
            )
        if end_node.location_index is not None:
            stops.append(
                RouteStop(
                    node_index=end_node.location_index,
                    kind="end",
                    entity_id=end_node.entity_id,
                    arrival_seconds=start_time,
                    departure_seconds=start_time,
                    wait_seconds=0,
                    service_seconds=0,
                    cumulative_loads=[0] * len(vehicle.capacities),
                )
            )
        empty_routes.append(
            RouteSchedule(
                vehicle_id=vehicle.id,
                stops=stops,
                distance_m=0,
                duration_seconds=0,
                cost=0.0,
                peak_loads=[0] * len(vehicle.capacities),
            )
        )
    return RoutingResult(
        variant_resolved=resolved_variant,
        total_distance_m=0,
        total_duration_seconds=0,
        total_cost=0.0,
        routes=empty_routes,
        dropped_ids=list(graph.pre_dropped_reasons.keys()),
        unassigned_reasons=dict(graph.pre_dropped_reasons),
    )


def solve_routing(problem: RoutingProblem) -> RoutingResult:
    """Solve any configured VRP variant (TSP, CVRP, VRPTW, MDHVRPTW, PDPTW) via OR-Tools."""
    resolved_variant = _resolve_variant(problem)
    graph = _build_routing_graph(problem)

    if not graph.job_node_indices and not graph.shipment_node_pairs:
        return _build_trivial_result(problem, resolved_variant, graph)

    num_vehicles = len(problem.vehicles)
    manager = pywrapcp.RoutingIndexManager(
        len(graph.nodes),
        num_vehicles,
        graph.starts,
        graph.ends,
    )
    routing = pywrapcp.RoutingModel(manager)

    use_monetary_costs = _configure_costs(problem, graph, manager, routing)
    time_dimension = _configure_time_dimension(
        problem, resolved_variant, graph, manager, routing
    )
    capacity_dimensions = _configure_capacity_dimensions(
        problem, resolved_variant, graph, manager, routing
    )
    _configure_skills_and_shipments(problem, graph, manager, routing, time_dimension)
    _configure_disjunctions(problem, graph, manager, routing, use_monetary_costs)

    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    if graph.shipment_node_pairs:
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
        )
    else:
        search_parameters.first_solution_strategy = (
            routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        )
    search_parameters.local_search_metaheuristic = (
        routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    )
    search_parameters.time_limit.seconds = problem.time_limit_seconds

    solution = routing.SolveWithParameters(search_parameters)
    if solution is None:
        raise VRPSolverError(
            "No feasible solution found for the active fleet, capacity, and time-window constraints."
        )

    return _extract_routing_result(
        problem=problem,
        resolved_variant=resolved_variant,
        graph=graph,
        manager=manager,
        routing=routing,
        solution=solution,
        time_dimension=time_dimension,
        capacity_dimensions=capacity_dimensions,
        use_monetary_costs=use_monetary_costs,
    )


def _extract_routing_result(
    problem: RoutingProblem,
    resolved_variant: str,
    graph: _RoutingGraph,
    manager: pywrapcp.RoutingIndexManager,
    routing: pywrapcp.RoutingModel,
    solution: pywrapcp.Assignment,
    time_dimension: Optional[pywrapcp.RoutingDimension],
    capacity_dimensions: List[Tuple[pywrapcp.RoutingDimension, bool]],
    use_monetary_costs: bool,
) -> RoutingResult:
    """Decode OR-Tools assignment into rich per-vehicle schedules and diagnostics."""
    routes: List[RouteSchedule] = []
    visited_job_nodes: set[int] = set()
    visited_shipment_groups: set[int] = set()
    num_metrics = len(problem.vehicles[0].capacities)

    for v_idx, vehicle in enumerate(problem.vehicles):
        index = routing.Start(v_idx)
        node_sequence: List[int] = []
        index_sequence: List[int] = []

        while not routing.IsEnd(index):
            node_sequence.append(manager.IndexToNode(index))
            index_sequence.append(index)
            index = solution.Value(routing.NextVar(index))
        node_sequence.append(manager.IndexToNode(index))
        index_sequence.append(index)

        stops: List[RouteStop] = []
        route_distance_m = 0
        peak_loads = [0] * num_metrics

        prev_departure = vehicle.time_window.start_seconds if vehicle.time_window else 0

        for pos, (node_idx, routing_idx) in enumerate(zip(node_sequence, index_sequence)):
            node = graph.nodes[node_idx]
            if pos > 0:
                prev_node_idx = node_sequence[pos - 1]
                route_distance_m += _node_distance_m(graph, prev_node_idx, node_idx)

            stop_kind: StopKind
            if pos == 0:
                stop_kind = "start"
            elif pos == len(node_sequence) - 1:
                stop_kind = "end"
            elif node.kind == "pickup":
                stop_kind = "pickup"
            elif node.kind == "delivery":
                stop_kind = "delivery"
            else:
                stop_kind = "job"

            if node.kind == "job":
                visited_job_nodes.add(node_idx)
            elif node.shipment_group is not None:
                visited_shipment_groups.add(node.shipment_group)

            # Timing extraction
            if time_dimension is not None:
                cumul_val = solution.Value(time_dimension.CumulVar(routing_idx))
                if pos == 0:
                    arrival_s = cumul_val
                    wait_s = 0
                    departure_s = cumul_val + node.service_seconds
                else:
                    travel_s = _node_travel_seconds(
                        graph, node_sequence[pos - 1], node_idx, vehicle.speed_factor
                    )
                    arrival_s = prev_departure + travel_s
                    service_start = max(arrival_s, cumul_val)
                    wait_s = max(0, service_start - arrival_s)
                    departure_s = service_start + node.service_seconds
            else:
                if pos == 0:
                    arrival_s = prev_departure
                else:
                    arrival_s = prev_departure + _node_travel_seconds(
                        graph, node_sequence[pos - 1], node_idx, vehicle.speed_factor
                    )
                wait_s = 0
                departure_s = arrival_s + node.service_seconds

            prev_departure = departure_s

            lateness_s = 0
            if node.time_windows:
                max_end = max(tw.end_seconds for tw in node.time_windows)
                effective_start = arrival_s + wait_s
                if effective_start > max_end:
                    lateness_s = effective_start - max_end

            if capacity_dimensions:
                cum_loads: List[int] = []
                for k_idx, (cap_dim, is_cumulative_delivery) in enumerate(capacity_dimensions):
                    if pos == len(node_sequence) - 1:
                        load_val = solution.Value(cap_dim.CumulVar(routing_idx))
                    else:
                        if is_cumulative_delivery:
                            load_val = (
                                solution.Value(cap_dim.CumulVar(routing_idx))
                                + node.deliveries[k_idx]
                            )
                        else:
                            load_val = (
                                solution.Value(cap_dim.CumulVar(routing_idx))
                                + node.pickups[k_idx]
                                - node.deliveries[k_idx]
                                + node.shipment_delta[k_idx]
                            )
                    cum_loads.append(load_val)
                    peak_loads[k_idx] = max(peak_loads[k_idx], load_val)
            else:
                cum_loads = [0] * num_metrics

            if node.location_index is None:
                continue

            stops.append(
                RouteStop(
                    node_index=node.location_index,
                    kind=stop_kind,
                    entity_id=node.entity_id,
                    arrival_seconds=arrival_s,
                    departure_seconds=departure_s,
                    wait_seconds=wait_s,
                    service_seconds=node.service_seconds,
                    lateness_seconds=lateness_s,
                    cumulative_loads=cum_loads,
                )
            )

        is_used = any(stop.kind in ("job", "pickup", "delivery") for stop in stops)
        if not is_used:
            route_distance_m = 0
            duration_s = 0
            route_cost = 0.0
        else:
            start_s = stops[0].arrival_seconds if stops else 0
            end_s = stops[-1].departure_seconds if stops else 0
            duration_s = max(0, end_s - start_s)
            rate_per_km = (
                vehicle.cost_per_km
                if vehicle.cost_per_km is not None
                else (1.0 if use_monetary_costs else 0.0)
            )
            route_cost = round(vehicle.fixed_cost + (route_distance_m / 1_000.0) * rate_per_km, 2)

        routes.append(
            RouteSchedule(
                vehicle_id=vehicle.id,
                stops=stops,
                distance_m=route_distance_m,
                duration_seconds=duration_s,
                cost=route_cost,
                peak_loads=peak_loads,
            )
        )

    dropped_ids = list(graph.pre_dropped_reasons.keys())
    unassigned_reasons = dict(graph.pre_dropped_reasons)

    for node_idx in graph.job_node_indices:
        if node_idx not in visited_job_nodes:
            entity_id = graph.nodes[node_idx].entity_id
            if entity_id is not None and entity_id not in unassigned_reasons:
                dropped_ids.append(entity_id)
                unassigned_reasons[entity_id] = (
                    "Excluded due to capacity or time-window constraints."
                )

    for p_node, _ in graph.shipment_node_pairs:
        node = graph.nodes[p_node]
        if (
            node.shipment_group not in visited_shipment_groups
            and node.entity_id is not None
            and node.entity_id not in unassigned_reasons
        ):
            dropped_ids.append(node.entity_id)
            unassigned_reasons[node.entity_id] = (
                "Paired shipment excluded due to capacity or time-window constraints."
            )

    total_distance_m = sum(r.distance_m for r in routes)
    total_duration_seconds = sum(r.duration_seconds for r in routes)
    total_cost = round(sum(r.cost for r in routes), 2)

    return RoutingResult(
        variant_resolved=resolved_variant,
        total_distance_m=total_distance_m,
        total_duration_seconds=total_duration_seconds,
        total_cost=total_cost,
        routes=routes,
        dropped_ids=dropped_ids,
        unassigned_reasons=unassigned_reasons,
    )


def _validate_vrp_inputs(
    locations: List[Tuple[float, float]],
    demands: List[int],
    vehicle_capacities: List[int],
    depot_index: int,
    time_limit_seconds: int,
) -> None:
    """Validate inputs before entering OR-Tools C++ bindings to prevent native aborts."""
    if not locations:
        raise VRPSolverError("At least one location (depot) is required.")

    for idx, (lat, lon) in enumerate(locations):
        if not (math.isfinite(lat) and math.isfinite(lon)):
            raise VRPSolverError(f"Location {idx} contains non-finite coordinates.")
        if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
            raise VRPSolverError(
                f"Location {idx} coordinates ({lat}, {lon}) are out of valid WGS84 bounds."
            )

    if len(demands) != len(locations):
        raise VRPSolverError(
            f"Length mismatch: {len(demands)} demands provided for {len(locations)} locations."
        )

    if not vehicle_capacities:
        raise VRPSolverError("At least one vehicle is required to solve routing.")

    for vehicle_idx, cap in enumerate(vehicle_capacities):
        if cap < 0:
            raise VRPSolverError(
                f"Vehicle {vehicle_idx} capacity must be non-negative (got {cap})."
            )

    if not (0 <= depot_index < len(locations)):
        raise VRPSolverError(
            f"depot_index {depot_index} is out of range for {len(locations)} locations."
        )

    for node_idx, demand in enumerate(demands):
        if demand < 0:
            raise VRPSolverError(
                f"Node {node_idx} demand must be non-negative (got {demand})."
            )

    if demands[depot_index] != 0:
        raise VRPSolverError(
            f"Depot node {depot_index} demand must be 0 (got {demands[depot_index]})."
        )

    if time_limit_seconds < 1:
        raise VRPSolverError(
            f"time_limit_seconds must be at least 1 (got {time_limit_seconds})."
        )


def solve_vrp(
    locations: List[Tuple[float, float]],
    demands: List[int],
    vehicle_capacities: List[int],
    depot_index: int = 0,
    time_limit_seconds: int = 30,
    allow_drops: bool = True,
    circuity_factor: float = 1.0,
) -> VRPSolution:
    """Solve a single-depot Capacitated VRP and return the legacy VRPSolution contract."""
    _validate_vrp_inputs(
        locations=locations,
        demands=demands,
        vehicle_capacities=vehicle_capacities,
        depot_index=depot_index,
        time_limit_seconds=time_limit_seconds,
    )

    if len(locations) == 1:
        num_vehicles = len(vehicle_capacities)
        return VRPSolution(
            routes=[[depot_index, depot_index] for _ in range(num_vehicles)],
            route_distances=[0] * num_vehicles,
            total_distance=0,
            dropped_nodes=[],
        )

    problem = RoutingProblem(
        variant="cvrp",
        locations=[
            LocationPoint(latitude=lat, longitude=lon) for lat, lon in locations
        ],
        vehicles=[
            VehicleSpec(
                id=f"V{idx + 1}",
                capacities=[cap],
                start_index=depot_index,
                end_index=depot_index,
            )
            for idx, cap in enumerate(vehicle_capacities)
        ],
        jobs=[
            DeliveryJob(
                id=str(idx),
                location_index=idx,
                deliveries=[demands[idx]],
                pickups=[0],
            )
            for idx in range(len(locations))
            if idx != depot_index
        ],
        circuity_factor=circuity_factor,
        time_limit_seconds=time_limit_seconds,
        allow_drops=allow_drops,
    )
    result = solve_routing(problem)

    return VRPSolution(
        routes=[[stop.node_index for stop in r.stops] for r in result.routes],
        route_distances=[r.distance_m for r in result.routes],
        total_distance=result.total_distance_m,
        dropped_nodes=sorted(int(job_id) for job_id in result.dropped_ids),
    )


def compute_naive_distance(
    locations: List[Tuple[float, float]],
    depot_index: int = 0,
    circuity_factor: float = 1.0,
) -> Tuple[int, List[int]]:
    """Compute total distance (metres) and sequence of a single-vehicle naive route following input order."""
    if not locations:
        raise VRPSolverError("At least one location is required for baseline distance.")
    if not (0 <= depot_index < len(locations)):
        raise VRPSolverError(
            f"depot_index {depot_index} is out of range for {len(locations)} locations."
        )

    matrix = build_distance_matrix(locations, circuity_factor=circuity_factor)
    non_depot = [i for i in range(len(locations)) if i != depot_index]
    order = [depot_index] + non_depot + [depot_index]

    total = 0
    for i in range(len(order) - 1):
        total += matrix[order[i]][order[i + 1]]

    return total, order

