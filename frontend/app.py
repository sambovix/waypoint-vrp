import sys
from pathlib import Path

# Add project root to sys.path to allow importing from backend
sys.path.append(str(Path(__file__).parent.parent))

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from backend.data_loader import load_csv, DataLoadError
from backend.solver import solve_vrp, compute_naive_distance, VRPSolverError

ROUTE_COLORS = [
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
    "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"
]

st.set_page_config(
    page_title="RouteOptim — VRP Solver",
    page_icon="🚚",
    layout="wide"
)

st.title("🚚 RouteOptim — Vehicle Routing Problem Solver")
st.markdown(
    "Optimize last-mile delivery logistics by computing ideal multi-vehicle routes with Google OR-Tools "
    "and comparing distance savings against naive sequential routing."
)

# --- Sidebar Configuration ---
st.sidebar.header("1. Data Input")
data_source = st.sidebar.radio(
    "Select Data Source",
    options=["Demo Dataset (Algiers - 20 stops)", "Upload Custom CSV"],
    index=0
)

file_bytes = None
file_name = "sample_deliveries.csv"

if data_source == "Upload Custom CSV":
    uploaded_file = st.sidebar.file_uploader(
        "Upload CSV file (id, latitude, longitude, demand)",
        type=["csv"]
    )
    if uploaded_file is not None:
        file_bytes = uploaded_file.getvalue()
        file_name = uploaded_file.name
else:
    sample_path = Path(__file__).parent.parent / "data" / "sample_deliveries.csv"
    if sample_path.exists():
        file_bytes = sample_path.read_bytes()
        file_name = "sample_deliveries.csv"

st.sidebar.header("2. Fleet Parameters")
num_vehicles = st.sidebar.number_input("Fleet Size (Vehicles)", min_value=1, max_value=20, value=3)
vehicle_capacity = st.sidebar.number_input("Vehicle Capacity (Units)", min_value=1, max_value=1000, value=60)
time_limit = st.sidebar.slider("Solver Time Budget (Seconds)", min_value=5, max_value=60, value=15)

solve_button = st.sidebar.button("Run Route Optimization", type="primary", use_container_width=True)

# --- Main Application Logic ---
if file_bytes is not None:
    try:
        delivery_data = load_csv(file_bytes, file_name)
        total_stops = len(delivery_data.ids) - 1
        total_demand = sum(delivery_data.demands[1:])
        total_fleet_capacity = num_vehicles * vehicle_capacity

        # Top summary bar
        st.info(
            f"**Dataset Loaded**: {total_stops} delivery stops | "
            f"**Total Demand**: {total_demand} units | "
            f"**Fleet Capacity**: {total_fleet_capacity} units ({num_vehicles} × {vehicle_capacity} units)"
        )

        if total_demand > total_fleet_capacity:
            st.warning(
                f"Total fleet capacity ({total_fleet_capacity} units) is less than total demand ({total_demand} units). "
                "Some delivery locations may be unassigned."
            )

        # Run optimization on click or auto-run for demo dataset
        if solve_button or data_source == "Demo Dataset (Algiers - 20 stops)":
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

                st.subheader("Optimization Performance & Distance Savings")
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Naive Tour Distance", f"{naive_dist_km:.2f} km")
                m2.metric("Optimized VRP Distance", f"{opt_dist_km:.2f} km")
                m3.metric("Distance Reduction", f"-{savings_pct:.1f}%", f"-{dist_saved_km:.2f} km")
                m4.metric("Active Fleet Utilization", f"{active_vehicles} / {num_vehicles} Vehicles")

                if solution.dropped_nodes:
                    st.error(
                        f"Unassigned Stops: {len(solution.dropped_nodes)} locations could not be serviced "
                        "due to fleet capacity limits. Consider increasing vehicle capacity or fleet size."
                    )

                # --- Map & Itinerary Visualizations ---
                tab_opt, tab_naive, tab_details = st.tabs([
                    "🗺️ Optimized VRP Routes Map",
                    "📍 Naive Baseline Route Map",
                    "📋 Route Details & Itineraries"
                ])

                depot_lat, depot_lon = delivery_data.locations[0]

                with tab_opt:
                    opt_map = folium.Map(location=[depot_lat, depot_lon], zoom_start=12, tiles="OpenStreetMap")

                    # Add Depot
                    folium.Marker(
                        [depot_lat, depot_lon],
                        popup=f"<b>Depot</b><br>{delivery_data.ids[0]}",
                        tooltip="Depot (Starting Point)",
                        icon=folium.Icon(color="red", icon="home", prefix="fa")
                    ).add_to(opt_map)

                    # Draw optimized vehicle routes
                    for vehicle_id, route in enumerate(solution.routes):
                        if len(route) <= 2:
                            continue

                        color = ROUTE_COLORS[vehicle_id % len(ROUTE_COLORS)]
                        route_coords = [delivery_data.locations[node] for node in route]

                        folium.PolyLine(
                            route_coords,
                            weight=4,
                            color=color,
                            opacity=0.85,
                            tooltip=f"Vehicle {vehicle_id + 1} Route ({solution.route_distances[vehicle_id] / 1000:.2f} km)"
                        ).add_to(opt_map)

                        # Draw stop markers with sequence numbers
                        for seq_idx, node in enumerate(route[1:-1], start=1):
                            node_id = delivery_data.ids[node]
                            demand = delivery_data.demands[node]
                            lat, lon = delivery_data.locations[node]
                            address_str = delivery_data.addresses[node] or ""

                            folium.CircleMarker(
                                location=[lat, lon],
                                radius=7,
                                popup=(
                                    f"<b>Vehicle {vehicle_id + 1} — Stop #{seq_idx}</b><br>"
                                    f"<b>ID:</b> {node_id}<br>"
                                    f"<b>Demand:</b> {demand} units<br>"
                                    f"<b>Address:</b> {address_str}"
                                ),
                                tooltip=f"Stop #{seq_idx}: {node_id} ({demand} u)",
                                color=color,
                                fill=True,
                                fillColor=color,
                                fillOpacity=0.85
                            ).add_to(opt_map)

                    st_folium(opt_map, width=1200, height=580, key="opt_map")

                with tab_naive:
                    naive_map = folium.Map(location=[depot_lat, depot_lon], zoom_start=12, tiles="OpenStreetMap")

                    folium.Marker(
                        [depot_lat, depot_lon],
                        popup=f"<b>Depot</b><br>{delivery_data.ids[0]}",
                        tooltip="Depot",
                        icon=folium.Icon(color="red", icon="home", prefix="fa")
                    ).add_to(naive_map)

                    naive_coords = [delivery_data.locations[node] for node in naive_order]
                    folium.PolyLine(
                        naive_coords,
                        weight=3,
                        color="#7f7f7f",
                        dash_array="5, 10",
                        opacity=0.8,
                        tooltip=f"Naive Unoptimized Tour ({naive_dist_km:.2f} km)"
                    ).add_to(naive_map)

                    for seq_idx, node in enumerate(naive_order[1:-1], start=1):
                        node_id = delivery_data.ids[node]
                        demand = delivery_data.demands[node]
                        lat, lon = delivery_data.locations[node]

                        folium.CircleMarker(
                            location=[lat, lon],
                            radius=6,
                            popup=f"<b>Naive Stop #{seq_idx}</b><br>ID: {node_id}<br>Demand: {demand}",
                            tooltip=f"Naive Stop #{seq_idx}: {node_id}",
                            color="#7f7f7f",
                            fill=True,
                            fillColor="#7f7f7f",
                            fillOpacity=0.7
                        ).add_to(naive_map)

                    st_folium(naive_map, width=1200, height=580, key="naive_map")

                with tab_details:
                    st.markdown("### Vehicle Itineraries & Capacity Utilization")
                    for vehicle_id, route in enumerate(solution.routes):
                        if len(route) <= 2:
                            st.info(f"**Vehicle {vehicle_id + 1}**: Unused (0 km)")
                            continue

                        v_distance_km = solution.route_distances[vehicle_id] / 1000.0
                        v_load = sum(delivery_data.demands[node] for node in route)
                        load_pct = (v_load / vehicle_capacity) * 100

                        with st.expander(
                            f"🚚 **Vehicle {vehicle_id + 1}** — {v_distance_km:.2f} km | "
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
                                    "Location ID": delivery_data.ids[node],
                                    "Coordinates": f"{lat:.4f}, {lon:.4f}",
                                    "Demand (Units)": d,
                                    "Cumulative Load": cum_demand,
                                    "Address": delivery_data.addresses[node] or "—"
                                })

                            st.dataframe(pd.DataFrame(table_rows), use_container_width=True)

            except VRPSolverError as err:
                st.error(f"Routing Error: {str(err)}")

    except DataLoadError as err:
        st.error(f"CSV Loading Error: {str(err)}")
else:
    st.info("Please select a dataset or upload a CSV file from the sidebar to begin.")
