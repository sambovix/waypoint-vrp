from __future__ import annotations

from typing import Any, List, Optional

import folium
import pandas as pd
import streamlit as st

from backend.analytics import SupplyChainImpact
from backend.models import RoutingResult
from frontend.components.state import format_clock, format_money


def build_standalone_map_html(export_map: folium.Map) -> bytes:
    """Serialize a standalone interactive Folium map safe for local file:// viewing."""
    raw_html = export_map.get_root().render()
    print_css = """
            <style>
            @media print {
                @page { size: landscape; margin: 0; }
                body, html {
                    margin: 0 !important; padding: 0 !important;
                    width: 100% !important; height: 100% !important;
                    overflow: visible !important;
                    -webkit-print-color-adjust: exact;
                }
                .folium-map, .leaflet-container {
                    position: absolute !important; top: 0 !important; left: 0 !important; right: 0 !important; bottom: 0 !important;
                    width: 100% !important; height: 100% !important;
                    border: none !important; margin: 0 !important; padding: 0 !important;
                }
                .leaflet-control-container { display: none !important; }
            }
            </style>
            <script>
            window.addEventListener('beforeprint', function() {
                window.dispatchEvent(new Event('resize'));
            });
            </script>
            """
    return raw_html.replace("</head>", f"{print_css}</head>").encode("utf-8")


def render_export_tab(
    result: RoutingResult,
    impact: SupplyChainImpact,
    opt_map: folium.Map,
    locations: List[tuple[float, float]],
    addresses: List[Optional[str]],
    ids: List[str],
    summary_context: dict[str, Any],
    clock_offset_seconds: int = 0,
) -> None:
    """Render export tables and download controls for CSV schedules, JSON results, and HTML maps."""
    st.markdown("### Export Optimized Routes")
    export_rows = []

    for schedule in result.routes:
        has_work = any(s.kind in ("job", "pickup", "delivery") for s in schedule.stops)
        if not has_work:
            continue
        for step_idx, stop in enumerate(schedule.stops):
            lat, lon = locations[stop.node_index]
            export_rows.append(
                {
                    "vehicle_id": schedule.vehicle_id,
                    "stop_sequence": step_idx,
                    "kind": stop.kind,
                    "entity_id": stop.entity_id or ids[stop.node_index],
                    "address": addresses[stop.node_index] or "",
                    "latitude": lat,
                    "longitude": lon,
                    "eta": format_clock(stop.arrival_seconds, clock_offset_seconds),
                    "wait_seconds": stop.wait_seconds,
                    "service_seconds": stop.service_seconds,
                    "departure": format_clock(stop.departure_seconds, clock_offset_seconds),
                    "cumulative_load": stop.cumulative_loads[0] if stop.cumulative_loads else 0,
                    "status": "Assigned",
                }
            )

    if export_rows:
        export_df = pd.DataFrame(export_rows)
        st.dataframe(export_df, use_container_width=True)

        c1, c2, c3 = st.columns(3)
        with c1:
            csv_data = export_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Download Routes (CSV)",
                data=csv_data,
                file_name="optimized_routes.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with c2:
            map_html = build_standalone_map_html(opt_map)
            st.download_button(
                label="Download Map (HTML)",
                data=map_html,
                file_name="optimized_map.html",
                mime="text/html",
                use_container_width=True,
                help="Open this HTML file in your browser to inspect or print as PDF.",
            )
        with c3:
            st.download_button(
                label="Download Result (JSON)",
                data=result.model_dump_json(indent=2).encode("utf-8"),
                file_name="routing_result.json",
                mime="application/json",
                use_container_width=True,
            )

    if result.dropped_ids:
        st.markdown("#### Unassigned Tasks Export")
        unassigned_df = pd.DataFrame(
            [
                {
                    "entity_id": eid,
                    "reason": result.unassigned_reasons.get(eid, ""),
                    "status": "Unassigned",
                }
                for eid in result.dropped_ids
            ]
        )
        st.dataframe(unassigned_df, use_container_width=True)

    st.markdown("---")
    st.markdown("### Solution Summary")
    summary = {
        **summary_context,
        "Resolved Variant": result.variant_resolved.upper(),
        "Optimized Distance (km)": f"{result.total_distance_m / 1000.0:,.1f}",
        "Total Fuel (Litres)": f"{impact.total_fuel_litres:,.1f}",
        "Total CO2 (kg)": f"{impact.total_co2_kg:,.1f}",
        f"Total Cost ({impact.currency})": format_money(impact.total_operating_cost, impact.currency),
        "Baseline Comparable": impact.baseline_comparable,
        "Distance Saved (km)": f"{impact.distance_saved_km:,.1f}",
        "CO2 Avoided (kg)": f"{impact.co2_emissions_avoided_kg:,.1f}",
        "Unassigned Count": len(result.dropped_ids),
    }
    st.json(summary)
