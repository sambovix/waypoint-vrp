from __future__ import annotations

import html
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from backend.analytics import SupplyChainImpact
from backend.models import RoutingResult
from frontend.components.map_view import ROUTE_COLORS
from frontend.components.state import format_clock, format_duration


def render_kpi_dashboard(
    result: RoutingResult,
    impact: SupplyChainImpact,
    naive_dist_km: Optional[float],
    fuel_l_per_100km: float,
    circuity_factor: float,
) -> None:
    """Render logistics efficiency and ESG KPI cards with semantic badges."""
    opt_dist_km = result.total_distance_m / 1000.0
    active_vehicles = sum(
        1 for route in result.routes if any(s.kind in ("job", "pickup", "delivery") for s in route.stops)
    )
    total_vehicles = len(result.routes)
    curr = html.escape(impact.currency)
    variant_badge = html.escape(result.variant_resolved.upper())

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        baseline_val = (
            f"{naive_dist_km:,.1f} km"
            if impact.baseline_comparable and naive_dist_km is not None
            else "N/A"
        )
        baseline_sub = (
            f"Road factor x{circuity_factor:.2f}"
            if impact.baseline_comparable
            else "Topology non-comparable"
        )
        st.markdown(
            f"""
            <div class="kpi-card kpi-slate">
                <div class="kpi-label">Sequential Baseline</div>
                <div class="kpi-value">{baseline_val}</div>
                <div class="kpi-pill kpi-pill-neutral">{baseline_sub}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k2:
        st.markdown(
            f"""
            <div class="kpi-card kpi-blue">
                <div class="kpi-label">Optimized Distance ({variant_badge})</div>
                <div class="kpi-value">{opt_dist_km:,.1f} km</div>
                <div class="kpi-pill kpi-pill-info">Drive Time: {format_duration(result.total_duration_seconds)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k3:
        if not impact.baseline_comparable:
            pill_cls = "kpi-pill-neutral"
            delta_text = "Baseline N/A"
            pct_text = "—"
        elif impact.distance_saved_km > 0.0:
            pill_cls = "kpi-pill-positive"
            delta_text = f"-{impact.distance_saved_km:,.1f} km saved"
            pct_text = f"-{impact.distance_savings_pct:.1f}%"
        else:
            pill_cls = "kpi-pill-neutral"
            delta_text = (
                "Multi-vehicle split required"
                if active_vehicles > 1
                else "Matches naive baseline"
            )
            pct_text = "0.0%"
        st.markdown(
            f"""
            <div class="kpi-card kpi-emerald">
                <div class="kpi-label">Distance Reduction</div>
                <div class="kpi-value">{pct_text}</div>
                <div class="kpi-pill {pill_cls}">{delta_text}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k4:
        util_pct = (active_vehicles / total_vehicles * 100.0) if total_vehicles > 0 else 0.0
        st.markdown(
            f"""
            <div class="kpi-card kpi-indigo">
                <div class="kpi-label">Fleet Utilization</div>
                <div class="kpi-value">{active_vehicles} / {total_vehicles}</div>
                <div class="kpi-pill kpi-pill-neutral">{util_pct:.0f}% dispatched</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        fuel_primary = (
            f"{impact.fuel_saved_litres:,.1f} L saved"
            if impact.baseline_comparable
            else f"{impact.total_fuel_litres:,.1f} L total"
        )
        fuel_pill = "kpi-pill-positive" if impact.baseline_comparable and impact.fuel_saved_litres > 0 else "kpi-pill-neutral"
        st.markdown(
            f"""
            <div class="kpi-card kpi-emerald">
                <div class="kpi-label">Fuel Impact</div>
                <div class="kpi-value">{fuel_primary}</div>
                <div class="kpi-pill {fuel_pill}">Model @ {fuel_l_per_100km:.1f} L/100km</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with sc2:
        co2_primary = (
            f"{impact.co2_emissions_avoided_kg:,.1f} kg saved"
            if impact.baseline_comparable
            else f"{impact.total_co2_kg:,.1f} kg Scope 1"
        )
        co2_pill = "kpi-pill-positive" if impact.baseline_comparable and impact.co2_emissions_avoided_kg > 0 else "kpi-pill-neutral"
        st.markdown(
            f"""
            <div class="kpi-card kpi-emerald">
                <div class="kpi-label">Carbon Footprint</div>
                <div class="kpi-value">{co2_primary}</div>
                <div class="kpi-pill {co2_pill}">GHG Protocol Scope 1</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with sc3:
        cost_primary = (
            f"{curr}{impact.estimated_cost_saved:,.2f} saved"
            if impact.baseline_comparable
            else f"{curr}{impact.total_operating_cost:,.2f} total"
        )
        cost_pill = "kpi-pill-positive" if impact.baseline_comparable and impact.estimated_cost_saved > 0 else "kpi-pill-neutral"
        st.markdown(
            f"""
            <div class="kpi-card kpi-indigo">
                <div class="kpi-label">Operating Economics</div>
                <div class="kpi-value">{cost_primary}</div>
                <div class="kpi-pill {cost_pill}">Fleet Cost: {curr}{impact.total_operating_cost:,.2f}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if not impact.baseline_comparable and impact.comparability_note:
        st.info(impact.comparability_note)


def render_route_legend(
    result: RoutingResult,
    vehicle_capacities: Dict[str, int],
) -> None:
    """Render compact color-coded fleet chips directly above the interactive route map."""
    chips: List[str] = []
    for v_idx, schedule in enumerate(result.routes):
        task_stops = [s for s in schedule.stops if s.kind in ("job", "pickup", "delivery")]
        if not task_stops:
            continue
        color = ROUTE_COLORS[v_idx % len(ROUTE_COLORS)]
        dist_km = schedule.distance_m / 1000.0
        peak = schedule.peak_loads[0] if schedule.peak_loads else 0
        cap = vehicle_capacities.get(schedule.vehicle_id, 0)
        load_str = f" &middot; {peak}/{cap}u" if cap > 0 else ""
        safe_id = html.escape(schedule.vehicle_id)
        chips.append(
            f'<span class="route-chip">'
            f'<span class="route-dot" style="background:{color};"></span>'
            f'<b>{safe_id}</b> &middot; {dist_km:,.1f} km &middot; {len(task_stops)} stops{load_str}'
            f"</span>"
        )

    if result.dropped_ids:
        chips.append(
            f'<span class="route-chip route-chip-warn">'
            f'<span class="route-dot" style="background:#0F172A;"></span>'
            f'<b>Unassigned</b> &middot; {len(result.dropped_ids)}'
            f"</span>"
        )

    if chips:
        st.markdown(
            f'<div class="route-legend">{"".join(chips)}</div>',
            unsafe_allow_html=True,
        )


def render_route_details(
    result: RoutingResult,
    addresses: List[Optional[str]],
    ids: List[str],
    vehicle_capacities: Dict[str, int],
    currency: str,
    clock_offset_seconds: int = 0,
) -> None:
    """Display per-vehicle itinerary tables with ETA, service, wait, and payload bars."""
    st.markdown("### Vehicle Itineraries")

    for idx, schedule in enumerate(result.routes):
        task_stops = [s for s in schedule.stops if s.kind in ("job", "pickup", "delivery")]
        if not task_stops:
            st.info(f"**{schedule.vehicle_id}**: Standby (0 km)")
            continue

        dist_km = schedule.distance_m / 1000.0
        peak_load = schedule.peak_loads[0] if schedule.peak_loads else 0
        cap = vehicle_capacities.get(schedule.vehicle_id, 0)
        load_pct = (peak_load / cap * 100.0) if cap > 0 else 0.0
        dur_str = format_duration(schedule.duration_seconds)

        header = (
            f"{schedule.vehicle_id} — {dist_km:,.1f} km | {dur_str} | "
            f"{len(task_stops)} stops | Peak Load: {peak_load}/{cap}u ({load_pct:.1f}%)"
        )
        if schedule.cost > 0:
            header += f" | Cost: {currency}{schedule.cost:,.2f}"

        with st.expander(header, expanded=(idx == 0)):
            if cap > 0:
                st.progress(
                    min(1.0, peak_load / cap),
                    text=f"Payload Utilization: {peak_load} / {cap} units ({load_pct:.1f}%)",
                )
            rows = []
            for step_pos, stop in enumerate(schedule.stops):
                loc_idx = stop.node_index
                rows.append(
                    {
                        "Step": step_pos,
                        "Type": stop.kind.title(),
                        "Entity": stop.entity_id or ids[loc_idx],
                        "Location": addresses[loc_idx] or ids[loc_idx],
                        "ETA": format_clock(stop.arrival_seconds, clock_offset_seconds),
                        "Wait": format_duration(stop.wait_seconds),
                        "Service": format_duration(stop.service_seconds),
                        "Departure": format_clock(stop.departure_seconds, clock_offset_seconds),
                        "Window": (
                            format_duration(stop.lateness_seconds) + " late"
                            if stop.lateness_seconds
                            else "On time"
                        ),
                        "Load (u)": stop.cumulative_loads[0] if stop.cumulative_loads else 0,
                    }
                )
            st.dataframe(pd.DataFrame(rows), use_container_width=True)

    if result.dropped_ids:
        st.markdown("### Unassigned Tasks")
        dropped_rows = [
            {"Task ID": entity_id, "Reason": result.unassigned_reasons.get(entity_id, "Constraint limit")}
            for entity_id in result.dropped_ids
        ]
        st.dataframe(pd.DataFrame(dropped_rows), use_container_width=True)
