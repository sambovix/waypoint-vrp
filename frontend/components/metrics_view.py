from __future__ import annotations

import html
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from backend.analytics import SupplyChainImpact
from backend.models import RoutingResult
from frontend.components.state import format_clock, format_duration


def render_kpi_dashboard(
    result: RoutingResult,
    impact: SupplyChainImpact,
    naive_dist_km: Optional[float],
    fuel_l_per_100km: float,
    circuity_factor: float,
) -> None:
    """Render logistics efficiency and ESG KPI cards with safe HTML escaping."""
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
            <div class="kpi-card">
                <div class="kpi-label">Sequential Baseline</div>
                <div class="kpi-value">{baseline_val}</div>
                <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">{baseline_sub}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k2:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Optimized Distance ({variant_badge})</div>
                <div class="kpi-value">{opt_dist_km:,.1f} km</div>
                <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Total Drive: {format_duration(result.total_duration_seconds)}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k3:
        if not impact.baseline_comparable:
            delta_text = "Restricted to comparable CVRP/TSP"
            pct_text = "—"
        elif impact.distance_saved_km > 0.0:
            delta_text = f"-{impact.distance_saved_km:,.1f} km saved"
            pct_text = f"-{impact.distance_savings_pct:.1f}%"
        else:
            delta_text = (
                "Multi-vehicle split required"
                if active_vehicles > 1
                else "Matches naive baseline"
            )
            pct_text = "0.0%"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Distance Reduction</div>
                <div class="kpi-value">{pct_text}</div>
                <div class="kpi-delta">{delta_text}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with k4:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Fleet Utilization</div>
                <div class="kpi-value">{active_vehicles} / {total_vehicles}</div>
                <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Active Vehicles</div>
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
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Fuel Consumption</div>
                <div class="kpi-value">{fuel_primary}</div>
                <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Model @ {fuel_l_per_100km:.1f}L/100km</div>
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
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">CO2 Footprint</div>
                <div class="kpi-value">{co2_primary}</div>
                <div class="kpi-delta">GHG Protocol Scope 1</div>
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
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Operating Economics</div>
                <div class="kpi-value">{cost_primary}</div>
                <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Total Cost: {curr}{impact.total_operating_cost:,.2f}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    if not impact.baseline_comparable and impact.comparability_note:
        st.info(impact.comparability_note)


def render_route_details(
    result: RoutingResult,
    addresses: List[Optional[str]],
    ids: List[str],
    vehicle_capacities: Dict[str, int],
    currency: str,
) -> None:
    """Display per-vehicle itinerary tables with ETA, service, wait, and payload tracking."""
    st.markdown("### Vehicle Itineraries")

    for idx, schedule in enumerate(result.routes):
        task_stops = [s for s in schedule.stops if s.kind in ("job", "pickup", "delivery")]
        if not task_stops:
            st.info(f"**{schedule.vehicle_id}**: Unused (0 km)")
            continue

        dist_km = schedule.distance_m / 1000.0
        peak_load = schedule.peak_loads[0] if schedule.peak_loads else 0
        cap = vehicle_capacities.get(schedule.vehicle_id, 0)
        load_pct = (peak_load / cap * 100.0) if cap > 0 else 0.0
        dur_str = format_duration(schedule.duration_seconds)

        header = (
            f"{schedule.vehicle_id}: {dist_km:,.1f} km | Duration: {dur_str} | "
            f"Peak Load: {peak_load}/{cap}u ({load_pct:.1f}%)"
        )
        if schedule.cost > 0:
            header += f" | Cost: {currency}{schedule.cost:,.2f}"

        with st.expander(header, expanded=(idx == 0)):
            rows = []
            for step_pos, stop in enumerate(schedule.stops):
                loc_idx = stop.node_index
                rows.append(
                    {
                        "Step": step_pos,
                        "Type": stop.kind.title(),
                        "Entity": stop.entity_id or ids[loc_idx],
                        "Location": addresses[loc_idx] or ids[loc_idx],
                        "ETA": format_clock(stop.arrival_seconds),
                        "Wait": format_duration(stop.wait_seconds),
                        "Service": format_duration(stop.service_seconds),
                        "Departure": format_clock(stop.departure_seconds),
                        "Lateness": format_duration(stop.lateness_seconds) if stop.lateness_seconds else "On time",
                        "Cumulative Load": stop.cumulative_loads[0] if stop.cumulative_loads else 0,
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
