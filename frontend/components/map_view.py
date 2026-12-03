from __future__ import annotations

import html
from typing import Dict, Iterable, List, Optional, Tuple

import folium

from backend.models import RoutingResult
from frontend.components.state import format_clock

ROUTE_COLORS = [
    "#2563EB", "#D97706", "#059669", "#DC2626", "#7C3AED",
    "#DB2777", "#4F46E5", "#0284C7", "#16A34A", "#CA8A04",
    "#6366F1", "#0891B2", "#EA580C", "#65A30D", "#BE185D",
]


def _create_base_map(
    locations: List[Tuple[float, float]],
    tiles: str = "OpenStreetMap",
) -> Tuple[folium.Map, List[List[float]]]:
    lats = [loc[0] for loc in locations]
    lons = [loc[1] for loc in locations]
    center_lat = sum(lats) / len(lats)
    center_lon = sum(lons) / len(lons)
    bounds = [[min(lats), min(lons)], [max(lats), max(lons)]]
    fmap = folium.Map(location=[center_lat, center_lon], tiles=tiles)
    return fmap, bounds


def build_optimized_map(
    locations: List[Tuple[float, float]],
    addresses: List[Optional[str]],
    ids: List[str],
    result: RoutingResult,
    depot_indices: Iterable[int],
    demands: Optional[List[int]] = None,
    dropped_node_indices: Optional[Dict[int, str]] = None,
    tiles: str = "OpenStreetMap",
) -> folium.Map:
    """Render optimized routes, depots, time schedules, and unassigned markers on Folium."""
    opt_map, bounds = _create_base_map(locations, tiles=tiles)

    for depot_idx in sorted(set(depot_indices)):
        d_lat, d_lon = locations[depot_idx]
        label = html.escape(addresses[depot_idx] or ids[depot_idx])
        folium.Marker(
            [d_lat, d_lon],
            popup=f"<b>Depot ({html.escape(ids[depot_idx])})</b><br>{label}",
            tooltip=f"Depot: {label}",
            icon=folium.Icon(color="red", icon="home", prefix="fa"),
        ).add_to(opt_map)

    for v_idx, schedule in enumerate(result.routes):
        task_stops = [s for s in schedule.stops if s.kind in ("job", "pickup", "delivery")]
        if not task_stops:
            continue

        color = ROUTE_COLORS[v_idx % len(ROUTE_COLORS)]
        route_coords = [locations[stop.node_index] for stop in schedule.stops]
        vid_safe = html.escape(schedule.vehicle_id)

        folium.PolyLine(
            route_coords,
            weight=4,
            color=color,
            opacity=0.85,
            tooltip=f"{vid_safe} ({schedule.distance_m / 1000.0:,.1f} km)",
        ).add_to(opt_map)

        seq = 0
        for stop in schedule.stops:
            if stop.kind in ("start", "end"):
                continue
            seq += 1
            node_idx = stop.node_index
            lat, lon = locations[node_idx]
            safe_label = html.escape(addresses[node_idx] or stop.entity_id or ids[node_idx])
            safe_entity = html.escape(stop.entity_id or ids[node_idx])
            kind_tag = (
                "Pickup"
                if stop.kind == "pickup"
                else ("Delivery" if stop.kind == "delivery" else "Stop")
            )
            demand_str = (
                f"<br><b>Quantity:</b> {demands[node_idx]}u"
                if demands is not None and node_idx < len(demands) and stop.kind == "job"
                else ""
            )
            eta_str = format_clock(stop.arrival_seconds)
            dep_str = format_clock(stop.departure_seconds)
            load_str = ", ".join(str(v) for v in stop.cumulative_loads)

            popup_html = (
                f"<b>{vid_safe}: {kind_tag} #{seq}</b><br>"
                f"<b>ID:</b> {safe_entity}<br>"
                f"<b>Location:</b> {safe_label}"
                f"{demand_str}<br>"
                f"<b>Schedule:</b> {eta_str} -> {dep_str}<br>"
                f"<b>Load:</b> {load_str}"
            )
            tooltip_html = f"{vid_safe} #{seq} ({kind_tag}): {safe_label} @ {eta_str}"

            if stop.kind == "pickup":
                folium.Marker(
                    location=[lat, lon],
                    popup=popup_html,
                    tooltip=tooltip_html,
                    icon=folium.Icon(color="green", icon="arrow-up", prefix="fa"),
                ).add_to(opt_map)
            elif stop.kind == "delivery":
                folium.Marker(
                    location=[lat, lon],
                    popup=popup_html,
                    tooltip=tooltip_html,
                    icon=folium.Icon(color="blue", icon="arrow-down", prefix="fa"),
                ).add_to(opt_map)
            else:
                folium.CircleMarker(
                    location=[lat, lon],
                    radius=6,
                    popup=popup_html,
                    tooltip=tooltip_html,
                    color=color,
                    fill=True,
                    fillColor=color,
                    fillOpacity=0.9,
                ).add_to(opt_map)

    if dropped_node_indices:
        for node_idx, reason in dropped_node_indices.items():
            if not (0 <= node_idx < len(locations)):
                continue
            lat, lon = locations[node_idx]
            safe_label = html.escape(addresses[node_idx] or ids[node_idx])
            safe_reason = html.escape(reason)
            folium.Marker(
                location=[lat, lon],
                popup=f"<b>Unassigned Stop</b><br>{safe_label}<br><i>{safe_reason}</i>",
                tooltip=f"Unassigned: {safe_label}",
                icon=folium.Icon(color="black", icon="exclamation-triangle", prefix="fa"),
            ).add_to(opt_map)

    opt_map.fit_bounds(bounds, padding=(25, 25))
    return opt_map


def build_naive_map(
    locations: List[Tuple[float, float]],
    addresses: List[Optional[str]],
    ids: List[str],
    naive_order: List[int],
    naive_dist_km: float,
    depot_index: int = 0,
    demands: Optional[List[int]] = None,
) -> folium.Map:
    """Render the sequential single-vehicle baseline route for side-by-side comparison."""
    naive_map, bounds = _create_base_map(locations)

    d_lat, d_lon = locations[depot_index]
    safe_depot = html.escape(addresses[depot_index] or ids[depot_index])
    folium.Marker(
        [d_lat, d_lon],
        popup=f"<b>Depot</b><br>{safe_depot}",
        tooltip="Depot",
        icon=folium.Icon(color="red", icon="home", prefix="fa"),
    ).add_to(naive_map)

    naive_coords = [locations[node] for node in naive_order]
    folium.PolyLine(
        naive_coords,
        weight=2,
        color="#64748B",
        dash_array="5, 8",
        opacity=0.75,
        tooltip=f"Naive Route ({naive_dist_km:,.1f} km)",
    ).add_to(naive_map)

    for seq_idx, node in enumerate(naive_order[1:-1], start=1):
        lat, lon = locations[node]
        safe_label = html.escape(addresses[node] or ids[node])
        demand_val = demands[node] if demands is not None and node < len(demands) else 0
        folium.CircleMarker(
            location=[lat, lon],
            radius=5,
            popup=f"<b>Naive Stop #{seq_idx}</b><br>Location: {safe_label}<br>Demand: {demand_val}",
            tooltip=f"Naive Stop #{seq_idx}: {safe_label}",
            color="#64748B",
            fill=True,
            fillColor="#64748B",
            fillOpacity=0.7,
        ).add_to(naive_map)

    naive_map.fit_bounds(bounds, padding=(25, 25))
    return naive_map
