import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from backend.data_loader import load_csv, DataLoadError, DeliveryData
from backend.solver import solve_vrp, compute_naive_distance, VRPSolverError

ROUTE_COLORS = [
    "#2563EB", "#D97706", "#059669", "#DC2626", "#7C3AED",
    "#DB2777", "#4F46E5", "#0284C7", "#16A34A", "#CA8A04"
]

st.set_page_config(
    page_title="RouteOptim: VRP Solver",
    page_icon="🚚",
    layout="wide"
)

# --- Shadcn UI & Notion Design System (Custom CSS) ---
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        color: #0F172A;
    }

    .notion-header-container {
        padding: 1.25rem 0 0.75rem 0;
        border-bottom: 1px solid #E2E8F0;
        margin-bottom: 1.5rem;
    }

    .notion-title {
        font-size: 2rem;
        font-weight: 700;
        letter-spacing: -0.025em;
        color: #0F172A;
        margin-bottom: 0.35rem;
    }

    .notion-subtitle {
        font-size: 0.95rem;
        color: #64748B;
        margin-bottom: 0.75rem;
    }

    .notion-badge {
        display: inline-flex;
        align-items: center;
        padding: 0.2rem 0.6rem;
        border-radius: 6px;
        font-size: 0.78rem;
        font-weight: 500;
        background-color: #F1F5F9;
        color: #334155;
        border: 1px solid #E2E8F0;
        margin-right: 0.5rem;
    }

    .shadcn-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1.25rem;
        box-shadow: 0 1px 2px 0 rgba(0, 0, 0, 0.03);
        margin-bottom: 1rem;
    }

    .shadcn-kpi-title {
        font-size: 0.8rem;
        font-weight: 500;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 0.25rem;
    }

    .shadcn-kpi-val {
        font-size: 1.6rem;
        font-weight: 700;
        color: #0F172A;
    }

    .shadcn-kpi-sub {
        font-size: 0.82rem;
        font-weight: 500;
        color: #10B981;
        margin-top: 0.2rem;
    }

    .stButton > button {
        border-radius: 6px;
        font-weight: 600;
        font-size: 0.9rem;
    }
</style>
""", unsafe_allow_html=True)

# Notion-style Header
st.markdown("""
<div class="notion-header-container">
    <div class="notion-title">🚚 RouteOptim: Vehicle Routing Problem Solver</div>
    <div class="notion-subtitle">Interactive last-mile delivery optimizer using Google OR-Tools & Haversine matrix.</div>
    <div>
        <span class="notion-badge">⚡ 100% Free & Offline</span>
        <span class="notion-badge">🌐 Multi-Country Support</span>
        <span class="notion-badge">📐 OR-Tools Metaheuristic</span>
    </div>
</div>
""", unsafe_allow_html=True)

# --- Sidebar Inputs & Country Selection ---
st.sidebar.header("1. Region & Data Selection")
data_source = st.sidebar.selectbox(
    "Select Region Preset",
    options=[
        "🇩🇿 Algeria (Local - 20 stops)",
        "🇫🇷 France / Paris Region",
        "🇺🇸 USA / New York Region",
        "🇯🇵 Japan / Tokyo Region",
        "🌍 Global / All Countries",
        "📁 Upload Custom CSV"
    ],
    index=0
)

raw_bytes = None
filename = "sample_deliveries.csv"

if "Upload Custom CSV" in data_source:
    uploaded = st.sidebar.file_uploader("Upload CSV file (id, latitude, longitude, demand, [country])", type=["csv"])
    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        filename = uploaded.name
else:
    sample_path = Path(__file__).parent.parent / "data" / "sample_deliveries.csv"
    if sample_path.exists():
        raw_bytes = sample_path.read_bytes()

if raw_bytes is not None:
    try:
        full_data = load_csv(raw_bytes, filename)

        # Region filtering
        if "Algeria" in data_source:
            target_country = "Algeria"
        elif "France" in data_source:
            target_country = "France"
        elif "USA" in data_source:
            target_country = "USA"
        elif "Japan" in data_source:
            target_country = "Japan"
        else:
            target_country = None

        # Filter dataset based on selection if country tags exist
        valid_indices = []
        countries_list = getattr(full_data, "countries", [])
        for idx, country in enumerate(countries_list):
            if target_country is None or (country and country.lower() == target_country.lower()):
                valid_indices.append(idx)

        # Fallback if no country column or no match
        if not valid_indices:
            valid_indices = list(range(len(full_data.ids)))

        filtered_ids = [full_data.ids[i] for i in valid_indices]
        filtered_locations = [full_data.locations[i] for i in valid_indices]
        filtered_demands = [full_data.demands[i] for i in valid_indices]
        filtered_addresses = [full_data.addresses[i] for i in valid_indices]
        filtered_countries = [countries_list[i] if i < len(countries_list) else None for i in valid_indices]

        st.sidebar.header("2. Origin & Destination Filtering")

        # Select Depot (Origin)
        depot_idx_in_filtered = st.sidebar.selectbox(
            "Select Origin / Depot Hub",
            options=list(range(len(filtered_ids))),
            format_func=lambda i: f"📍 {filtered_addresses[i] or filtered_ids[i]} ({filtered_ids[i]})",
            index=0
        )

        # Select Delivery Destinations
        available_dest_indices = [i for i in range(len(filtered_ids)) if i != depot_idx_in_filtered]
        selected_dest_indices = st.sidebar.multiselect(
            "Select Delivery Stops (Destinations)",
            options=available_dest_indices,
            default=available_dest_indices,
            format_func=lambda i: f"{filtered_addresses[i] or filtered_ids[i]} (Demand: {filtered_demands[i]}u)"
        )

        # Build active dataset based on user selections
        active_indices = [depot_idx_in_filtered] + selected_dest_indices
        delivery_data = DeliveryData(
            ids=[filtered_ids[i] for i in active_indices],
            locations=[filtered_locations[i] for i in active_indices],
            demands=[filtered_demands[i] for i in active_indices],
            addresses=[filtered_addresses[i] for i in active_indices],
            countries=[filtered_countries[i] for i in active_indices]
        )
        # Ensure depot demand is 0
        delivery_data.demands[0] = 0

        st.sidebar.header("3. Fleet Parameters")
        num_vehicles = st.sidebar.number_input("Fleet Size (Vehicles)", min_value=1, max_value=20, value=3)
        vehicle_capacity = st.sidebar.number_input("Vehicle Capacity (Units)", min_value=1, max_value=1000, value=80)
        time_limit = st.sidebar.slider("Solver Time Budget (Seconds)", min_value=5, max_value=60, value=15)

        solve_button = st.sidebar.button("Run Route Optimization", type="primary", use_container_width=True)

        # Main Workspace UI
        total_stops = len(delivery_data.ids) - 1
        total_demand = sum(delivery_data.demands[1:])
        total_fleet_capacity = num_vehicles * vehicle_capacity

        # Top summary card (Shadcn UI style)
        st.markdown(f"""
        <div class="shadcn-card">
            <div style="font-weight:600; font-size:1.05rem; margin-bottom:0.4rem;">🎯 Active VRP Configuration</div>
            <div style="font-size:0.9rem; color:#475569;">
                <b>Origin Hub:</b> {delivery_data.addresses[0] or delivery_data.ids[0]} &nbsp;|&nbsp;
                <b>Stops Selected:</b> {total_stops} locations &nbsp;|&nbsp;
                <b>Total Cargo Demand:</b> {total_demand} units &nbsp;|&nbsp;
                <b>Fleet Capacity:</b> {total_fleet_capacity} units ({num_vehicles} × {vehicle_capacity}u)
            </div>
        </div>
        """, unsafe_allow_html=True)

        if total_demand > total_fleet_capacity:
            st.warning(
                f"⚠️ Total fleet capacity ({total_fleet_capacity}u) is less than total demand ({total_demand}u). "
                "Some delivery stops may be unassigned."
            )

        if solve_button or True:  # Auto-run for current selections
            capacities = [vehicle_capacity] * num_vehicles
            naive_dist_m, naive_order = compute_naive_distance(delivery_data.locations)

            try:
                solution = solve_vrp(
                    locations=delivery_data.locations,
                    demands=delivery_data.demands,
                    vehicle_capacities=capacities,
                    time_limit_seconds=time_limit
                )

                opt_dist_m = solution.total_distance
                naive_dist_km = naive_dist_m / 1000.0
                opt_dist_km = opt_dist_m / 1000.0
                dist_saved_km = max(0.0, naive_dist_km - opt_dist_km)
                savings_pct = (dist_saved_km / naive_dist_km * 100) if naive_dist_km > 0 else 0.0
                active_vehicles = sum(1 for dist in solution.route_distances if dist > 0)

                # Shadcn KPI Cards Grid
                k1, k2, k3, k4 = st.columns(4)
                with k1:
                    st.markdown(f"""
                    <div class="shadcn-card">
                        <div class="shadcn-kpi-title">Naive Sequential Distance</div>
                        <div class="shadcn-kpi-val">{naive_dist_km:,.1f} km</div>
                    </div>
                    """, unsafe_allow_html=True)

                with k2:
                    st.markdown(f"""
                    <div class="shadcn-card">
                        <div class="shadcn-kpi-title">Optimized VRP Distance</div>
                        <div class="shadcn-kpi-val">{opt_dist_km:,.1f} km</div>
                    </div>
                    """, unsafe_allow_html=True)

                with k3:
                    st.markdown(f"""
                    <div class="shadcn-card">
                        <div class="shadcn-kpi-title">Distance Reduction</div>
                        <div class="shadcn-kpi-val">-{savings_pct:.1f}%</div>
                        <div class="shadcn-kpi-sub">↓ -{dist_saved_km:,.1f} km saved</div>
                    </div>
                    """, unsafe_allow_html=True)

                with k4:
                    st.markdown(f"""
                    <div class="shadcn-card">
                        <div class="shadcn-kpi-title">Fleet Utilization</div>
                        <div class="shadcn-kpi-val">{active_vehicles} / {num_vehicles}</div>
                        <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Active Vehicles</div>
                    </div>
                    """, unsafe_allow_html=True)

                if solution.dropped_nodes:
                    st.error(
                        f"Unassigned Stops: {len(solution.dropped_nodes)} locations could not be serviced "
                        "due to fleet capacity limits. Consider increasing vehicle capacity or fleet size."
                    )

                # Map & Details Tabs
                tab_opt, tab_naive, tab_details = st.tabs([
                    "🗺️ Optimized VRP Routes Map",
                    "📍 Naive Baseline Route Map",
                    "📋 Route Itineraries & Payload"
                ])

                lats = [loc[0] for loc in delivery_data.locations]
                lons = [loc[1] for loc in delivery_data.locations]
                lat_spread = max(lats) - min(lats) if len(lats) > 1 else 0.1
                lon_spread = max(lons) - min(lons) if len(lons) > 1 else 0.1

                is_global = (lat_spread > 20 or lon_spread > 30)
                center_lat = sum(lats) / len(lats)
                center_lon = sum(lons) / len(lons)
                zoom_start = 3 if is_global else 12

                with tab_opt:
                    opt_map = folium.Map(
                        location=[center_lat, center_lon],
                        zoom_start=zoom_start,
                        tiles="CartoDB positron"
                    )

                    depot_lat, depot_lon = delivery_data.locations[0]
                    folium.Marker(
                        [depot_lat, depot_lon],
                        popup=f"<b>Depot Hub</b><br>{delivery_data.addresses[0] or delivery_data.ids[0]}",
                        tooltip="Depot Hub",
                        icon=folium.Icon(color="red", icon="home", prefix="fa")
                    ).add_to(opt_map)

                    for vehicle_id, route in enumerate(solution.routes):
                        if len(route) <= 2:
                            continue

                        color = ROUTE_COLORS[vehicle_id % len(ROUTE_COLORS)]
                        route_coords = [delivery_data.locations[node] for node in route]

                        folium.PolyLine(
                            route_coords,
                            weight=3,
                            color=color,
                            opacity=0.85,
                            tooltip=f"Vehicle {vehicle_id + 1} Route ({solution.route_distances[vehicle_id] / 1000:,.1f} km)"
                        ).add_to(opt_map)

                        for seq_idx, node in enumerate(route[1:-1], start=1):
                            node_id = delivery_data.ids[node]
                            demand = delivery_data.demands[node]
                            lat, lon = delivery_data.locations[node]
                            address_str = delivery_data.addresses[node] or ""

                            folium.CircleMarker(
                                location=[lat, lon],
                                radius=6,
                                popup=(
                                    f"<b>Vehicle {vehicle_id + 1}: Stop #{seq_idx}</b><br>"
                                    f"<b>Location:</b> {address_str or node_id}<br>"
                                    f"<b>Demand:</b> {demand} units"
                                ),
                                tooltip=f"Stop #{seq_idx}: {address_str or node_id} ({demand}u)",
                                color=color,
                                fill=True,
                                fillColor=color,
                                fillOpacity=0.9
                            ).add_to(opt_map)

                    st_folium(opt_map, width=1200, height=580, key="opt_map")

                with tab_naive:
                    naive_map = folium.Map(
                        location=[center_lat, center_lon],
                        zoom_start=zoom_start,
                        tiles="CartoDB positron"
                    )

                    folium.Marker(
                        [depot_lat, depot_lon],
                        popup=f"<b>Depot Hub</b><br>{delivery_data.addresses[0] or delivery_data.ids[0]}",
                        tooltip="Depot Hub",
                        icon=folium.Icon(color="red", icon="home", prefix="fa")
                    ).add_to(naive_map)

                    naive_coords = [delivery_data.locations[node] for node in naive_order]
                    folium.PolyLine(
                        naive_coords,
                        weight=2,
                        color="#64748B",
                        dash_array="5, 8",
                        opacity=0.75,
                        tooltip=f"Naive Route ({naive_dist_km:,.1f} km)"
                    ).add_to(naive_map)

                    for seq_idx, node in enumerate(naive_order[1:-1], start=1):
                        node_id = delivery_data.ids[node]
                        demand = delivery_data.demands[node]
                        lat, lon = delivery_data.locations[node]
                        address_str = delivery_data.addresses[node] or ""

                        folium.CircleMarker(
                            location=[lat, lon],
                            radius=5,
                            popup=f"<b>Naive Stop #{seq_idx}</b><br>Location: {address_str or node_id}<br>Demand: {demand}",
                            tooltip=f"Naive Stop #{seq_idx}: {address_str or node_id}",
                            color="#64748B",
                            fill=True,
                            fillColor="#64748B",
                            fillOpacity=0.7
                        ).add_to(naive_map)

                    st_folium(naive_map, width=1200, height=580, key="naive_map")

                with tab_details:
                    st.markdown("### Vehicle Itineraries & Capacity Breakdown")
                    for vehicle_id, route in enumerate(solution.routes):
                        if len(route) <= 2:
                            st.info(f"**Vehicle {vehicle_id + 1}**: Unused (0 km)")
                            continue

                        v_distance_km = solution.route_distances[vehicle_id] / 1000.0
                        v_load = sum(delivery_data.demands[node] for node in route)
                        load_pct = (v_load / vehicle_capacity) * 100

                        with st.expander(
                            f"🚚 **Vehicle {vehicle_id + 1}**: {v_distance_km:,.1f} km | "
                            f"Payload: {v_load} / {vehicle_capacity} units ({load_pct:.1f}% capacity)",
                            expanded=(vehicle_id == 0)
                        ):
                            table_rows = []
                            cum_demand = 0
                            for step_idx, node in enumerate(route):
                                stop_label = "Depot (Start)" if step_idx == 0 else (
                                    "Depot (End)" if step_idx == len(route) - 1 else f"Stop #{step_idx}"
                                )
                                d = delivery_data.demands[node]
                                cum_demand += d
                                lat, lon = delivery_data.locations[node]
                                table_rows.append({
                                    "Sequence": stop_label,
                                    "Location / City": delivery_data.addresses[node] or delivery_data.ids[node],
                                    "Coordinates": f"{lat:.4f}, {lon:.4f}",
                                    "Demand (Units)": d,
                                    "Cumulative Load": cum_demand
                                })

                            st.dataframe(pd.DataFrame(table_rows), use_container_width=True)

            except VRPSolverError as err:
                st.error(f"Routing Error: {str(err)}")

    except DataLoadError as err:
        st.error(f"CSV Loading Error: {str(err)}")
else:
    st.info("Please select a region preset or upload a CSV file from the sidebar.")
