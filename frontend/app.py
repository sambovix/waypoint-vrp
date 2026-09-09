import sys
from pathlib import Path
import importlib

sys.path.append(str(Path(__file__).parent.parent))

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

import backend.data_loader
importlib.reload(backend.data_loader)
from backend.data_loader import load_csv, DataLoadError, DeliveryData

import backend.solver
importlib.reload(backend.solver)
from backend.solver import solve_vrp, compute_naive_distance, VRPSolverError

import backend.analytics
importlib.reload(backend.analytics)
from backend.analytics import compute_supply_chain_impact

ROUTE_COLORS = [
    "#2563EB", "#D97706", "#059669", "#DC2626", "#7C3AED",
    "#DB2777", "#4F46E5", "#0284C7", "#16A34A", "#CA8A04",
    "#6366F1", "#0891B2", "#EA580C", "#65A30D", "#BE185D"
]

st.set_page_config(
    page_title="RouteOptim: VRP Solver",
    page_icon="🚚",
    layout="wide"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        color: #0F172A;
    }

    .main-header {
        padding: 1.25rem 0 0.75rem 0;
        border-bottom: 1px solid #E2E8F0;
        margin-bottom: 1.5rem;
    }

    .main-title {
        font-size: 2rem;
        font-weight: 700;
        letter-spacing: -0.025em;
        color: #0F172A;
        margin-bottom: 0.35rem;
    }

    .main-subtitle {
        font-size: 0.95rem;
        color: #64748B;
        margin-bottom: 0.75rem;
    }

    .tag {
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

    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1.25rem;
        box-shadow: 0 1px 2px 0 rgba(0, 0, 0, 0.03);
        margin-bottom: 1rem;
    }

    .kpi-label {
        font-size: 0.8rem;
        font-weight: 500;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 0.25rem;
    }

    .kpi-value {
        font-size: 1.6rem;
        font-weight: 700;
        color: #0F172A;
    }

    .kpi-delta {
        font-size: 0.82rem;
        font-weight: 500;
        color: #10B981;
        margin-top: 0.2rem;
    }

    .config-summary {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1.25rem;
        box-shadow: 0 1px 2px 0 rgba(0, 0, 0, 0.03);
        margin-bottom: 1rem;
    }

    .stButton > button {
        border-radius: 6px;
        font-weight: 600;
        font-size: 0.9rem;
    }
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="main-header">
    <div class="main-title">🚚 RouteOptim</div>
    <div class="main-subtitle">Vehicle Routing Problem Solver using OR-Tools and Haversine distance matrix.</div>
    <div>
        <span class="tag">100% Free and Offline</span>
        <span class="tag">Multi-Country Support</span>
        <span class="tag">OR-Tools Metaheuristic</span>
    </div>
</div>
""", unsafe_allow_html=True)


def detect_countries(data: DeliveryData) -> list[str]:
    """Extract unique country values from loaded data."""
    seen: set[str] = set()
    result: list[str] = []
    countries = getattr(data, "countries", [])
    for c in countries:
        if c and c.strip() and c.strip() not in seen:
            seen.add(c.strip())
            result.append(c.strip())
    return sorted(result)


def filter_by_country(data: DeliveryData, country: str | None) -> list[int]:
    """Return row indices matching the given country, or all indices if None."""
    if country is None:
        return list(range(len(data.ids)))

    indices = []
    countries = getattr(data, "countries", [])
    for idx, c in enumerate(countries):
        if c and c.strip().lower() == country.lower():
            indices.append(idx)
    return indices


def recommend_fleet(total_demand: int, stop_count: int) -> tuple[int, int]:
    """Suggest fleet size and capacity based on demand distribution."""
    if stop_count <= 5:
        return 2, max(30, total_demand)
    if stop_count <= 15:
        vehicles = max(2, stop_count // 5)
        capacity = max(40, (total_demand // vehicles) + 20)
        return vehicles, capacity
    vehicles = max(3, stop_count // 7)
    capacity = max(50, (total_demand // vehicles) + 15)
    return min(vehicles, 15), min(capacity, 500)


# --- Sidebar ---
st.sidebar.header("1. Data Input")

input_mode = st.sidebar.radio(
    "How would you like to load data?",
    options=["Use built-in demo dataset", "Upload my own CSV"],
    index=0
)

raw_bytes: bytes | None = None
filename = "sample_deliveries.csv"

if input_mode == "Upload my own CSV":
    uploaded = st.sidebar.file_uploader(
        "Upload CSV (id, latitude, longitude, demand, country)",
        type=["csv"]
    )
    if uploaded is not None:
        raw_bytes = uploaded.getvalue()
        filename = uploaded.name
else:
    sample_path = Path(__file__).parent.parent / "data" / "sample_deliveries.csv"
    if sample_path.exists():
        raw_bytes = sample_path.read_bytes()

if raw_bytes is None:
    st.info("Upload a CSV file or select the demo dataset to begin.")
    st.stop()

try:
    full_data = load_csv(raw_bytes, filename)
except DataLoadError as err:
    st.error(f"CSV Loading Error: {err}")
    st.stop()

available_countries = detect_countries(full_data)

st.sidebar.header("2. Country Selection")

if available_countries:
    selected_country = st.sidebar.selectbox(
        "Routing region",
        options=available_countries,
        index=0
    )
else:
    selected_country = None
    st.sidebar.info("No country column detected. Using all locations.")

valid_indices = filter_by_country(full_data, selected_country)

if not valid_indices:
    st.warning("No locations found for the selected country.")
    st.stop()

filtered_ids = [full_data.ids[i] for i in valid_indices]
filtered_locations = [full_data.locations[i] for i in valid_indices]
filtered_demands = [full_data.demands[i] for i in valid_indices]
filtered_addresses = [full_data.addresses[i] for i in valid_indices]
countries_list = getattr(full_data, "countries", [])
filtered_countries = [
    countries_list[i] if i < len(countries_list) else None
    for i in valid_indices
]

# --- Origin / Destination Selection ---
st.sidebar.header("3. Origin and Destinations")

depot_idx = st.sidebar.selectbox(
    "Origin depot",
    options=list(range(len(filtered_ids))),
    format_func=lambda i: f"{filtered_addresses[i] or filtered_ids[i]} ({filtered_ids[i]})",
    index=0
)

available_dest = [i for i in range(len(filtered_ids)) if i != depot_idx]

with st.sidebar.expander("📍 Customize Delivery Stops", expanded=False):
    st.markdown("<small>If left empty, all stops in the region will be used.</small>", unsafe_allow_html=True)
    selected_dest = st.multiselect(
        "Select specific stops to include",
        options=available_dest,
        default=[],
        format_func=lambda i: f"{filtered_addresses[i] or filtered_ids[i]} ({filtered_demands[i]}u)",
        placeholder="Select specific stops...",
        label_visibility="collapsed"
    )

if not selected_dest:
    selected_dest = available_dest

active_indices = [depot_idx] + selected_dest
delivery_data = DeliveryData(
    ids=[filtered_ids[i] for i in active_indices],
    locations=[filtered_locations[i] for i in active_indices],
    demands=[filtered_demands[i] for i in active_indices],
    addresses=[filtered_addresses[i] for i in active_indices]
)
delivery_data.demands[0] = 0

total_stops = len(delivery_data.ids) - 1
total_demand = sum(delivery_data.demands[1:])
rec_vehicles, rec_capacity = recommend_fleet(total_demand, total_stops)

# --- Fleet Configuration ---
st.sidebar.header("4. Fleet Configuration")

with st.sidebar.form("fleet_config_form"):
    num_vehicles = st.number_input(
        "Fleet size (vehicles)", min_value=1, max_value=20, value=rec_vehicles
    )
    vehicle_capacity = st.number_input(
        "Vehicle capacity (units)", min_value=1, max_value=1000, value=rec_capacity
    )
    time_limit = st.slider(
        "Solver time budget (seconds)", min_value=5, max_value=60, value=15
    )
    
    solve_button = st.form_submit_button(
        "Optimize Routes", type="primary", use_container_width=True
    )

total_fleet_capacity = num_vehicles * vehicle_capacity

# --- Configuration Summary ---
country_label = selected_country or "All"
st.markdown(f"""
<div class="config-summary">
    <div style="font-weight:600; font-size:1.05rem; margin-bottom:0.4rem;">Active Configuration</div>
    <div style="font-size:0.9rem; color:#475569;">
        <b>Region:</b> {country_label} &nbsp;|&nbsp;
        <b>Origin:</b> {delivery_data.addresses[0] or delivery_data.ids[0]} &nbsp;|&nbsp;
        <b>Stops:</b> {total_stops} &nbsp;|&nbsp;
        <b>Total demand:</b> {total_demand}u &nbsp;|&nbsp;
        <b>Fleet:</b> {num_vehicles} x {vehicle_capacity}u = {total_fleet_capacity}u
    </div>
</div>
""", unsafe_allow_html=True)

if total_demand > total_fleet_capacity:
    st.warning(
        f"Fleet capacity ({total_fleet_capacity}u) is below total demand ({total_demand}u). "
        "Some stops may be left unassigned."
    )

current_inputs_key = hash(str(active_indices))
if st.session_state.get("last_inputs_key") != current_inputs_key:
    st.session_state.solve_clicked = False
    st.session_state.last_inputs_key = current_inputs_key

if solve_button:
    st.session_state.solve_clicked = True

if not st.session_state.get("solve_clicked", False):
    st.info("Configure parameters in the sidebar, then click Optimize Routes.")
    st.stop()

capacities = [vehicle_capacity] * num_vehicles
naive_dist_m, naive_order = compute_naive_distance(delivery_data.locations)

try:
    with st.spinner("Running OR-Tools solver..."):
        solution = solve_vrp(
            locations=delivery_data.locations,
            demands=delivery_data.demands,
            vehicle_capacities=capacities,
            time_limit_seconds=time_limit
        )
except VRPSolverError as err:
    st.error(f"Routing Error: {err}")
    st.stop()

opt_dist_m = solution.total_distance
naive_dist_km = naive_dist_m / 1000.0
opt_dist_km = opt_dist_m / 1000.0
dist_saved_km = max(0.0, naive_dist_km - opt_dist_km)
savings_pct = (dist_saved_km / naive_dist_km * 100) if naive_dist_km > 0 else 0.0
active_vehicles = sum(1 for d in solution.route_distances if d > 0)

impact = compute_supply_chain_impact(naive_dist_km, opt_dist_km)

# --- KPI Cards: Logistics & Fleet Performance ---
k1, k2, k3, k4 = st.columns(4)
with k1:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">Naive Sequential Distance</div>
        <div class="kpi-value">{naive_dist_km:,.1f} km</div>
    </div>
    """, unsafe_allow_html=True)

with k2:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">Optimized VRP Distance</div>
        <div class="kpi-value">{opt_dist_km:,.1f} km</div>
    </div>
    """, unsafe_allow_html=True)

with k3:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">Distance Reduction</div>
        <div class="kpi-value">-{savings_pct:.1f}%</div>
        <div class="kpi-delta">-{dist_saved_km:,.1f} km saved</div>
    </div>
    """, unsafe_allow_html=True)

with k4:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">Fleet Utilization</div>
        <div class="kpi-value">{active_vehicles} / {num_vehicles}</div>
        <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Active Vehicles</div>
    </div>
    """, unsafe_allow_html=True)

# --- KPI Cards: Supply Chain & ESG Impact ---
sc1, sc2, sc3 = st.columns(3)
with sc1:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">Fuel Saved</div>
        <div class="kpi-value">{impact.fuel_saved_litres:,.1f} L</div>
        <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Est. @ 10.5L/100km</div>
    </div>
    """, unsafe_allow_html=True)

with sc2:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">CO2 Emissions Avoided</div>
        <div class="kpi-value">{impact.co2_emissions_avoided_kg:,.1f} kg</div>
        <div class="kpi-delta">GHG Protocol Scope 1</div>
    </div>
    """, unsafe_allow_html=True)

with sc3:
    st.markdown(f"""
    <div class="kpi-card">
        <div class="kpi-label">Est. Operational Savings</div>
        <div class="kpi-value">${impact.estimated_cost_saved:,.2f}</div>
        <div style="font-size:0.82rem; color:#64748B; margin-top:0.2rem;">Fuel & Operating Costs</div>
    </div>
    """, unsafe_allow_html=True)

if solution.dropped_nodes:
    st.error(
        f"Unassigned stops: {len(solution.dropped_nodes)} locations could not be serviced. "
        "Increase vehicle capacity or fleet size."
    )

# --- Map and Details Tabs ---
tab_opt, tab_naive, tab_details, tab_export = st.tabs([
    "Optimized Routes", "Naive Baseline", "Route Details", "Export"
])

lats = [loc[0] for loc in delivery_data.locations]
lons = [loc[1] for loc in delivery_data.locations]
center_lat = sum(lats) / len(lats)
center_lon = sum(lons) / len(lons)

lat_spread = max(lats) - min(lats) if len(lats) > 1 else 0.1
lon_spread = max(lons) - min(lons) if len(lons) > 1 else 0.1
bounds = [[min(lats), min(lons)], [max(lats), max(lons)]]
zoom_start = 13 if (lat_spread < 0.15 and lon_spread < 0.15) else (11 if (lat_spread < 0.5) else 9)

with tab_opt:
    opt_map = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=zoom_start,
        tiles="OpenStreetMap"
    )

    depot_lat, depot_lon = delivery_data.locations[0]
    folium.Marker(
        [depot_lat, depot_lon],
        popup=f"<b>Depot</b><br>{delivery_data.addresses[0] or delivery_data.ids[0]}",
        tooltip="Depot",
        icon=folium.Icon(color="red", icon="home", prefix="fa")
    ).add_to(opt_map)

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
            tooltip=f"Vehicle {vehicle_id + 1} ({solution.route_distances[vehicle_id] / 1000:,.1f} km)"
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

    opt_map.fit_bounds(bounds, padding=(25, 25))
    st_folium(opt_map, use_container_width=True, height=580, key="opt_map", returned_objects=[])

with tab_naive:
    naive_map = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=zoom_start,
        tiles="OpenStreetMap"
    )

    folium.Marker(
        [depot_lat, depot_lon],
        popup=f"<b>Depot</b><br>{delivery_data.addresses[0] or delivery_data.ids[0]}",
        tooltip="Depot",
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

    naive_map.fit_bounds(bounds, padding=(25, 25))
    st_folium(naive_map, use_container_width=True, height=580, key="naive_map", returned_objects=[])

with tab_details:
    st.markdown("### Vehicle Itineraries")
    for vehicle_id, route in enumerate(solution.routes):
        if len(route) <= 2:
            st.info(f"**Vehicle {vehicle_id + 1}**: Unused (0 km)")
            continue

        v_distance_km = solution.route_distances[vehicle_id] / 1000.0
        v_load = sum(delivery_data.demands[node] for node in route)
        load_pct = (v_load / vehicle_capacity) * 100

        with st.expander(
            f"Vehicle {vehicle_id + 1}: {v_distance_km:,.1f} km | "
            f"Payload: {v_load}/{vehicle_capacity}u ({load_pct:.1f}%)",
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
                    "Location": delivery_data.addresses[node] or delivery_data.ids[node],
                    "Coordinates": f"{lat:.4f}, {lon:.4f}",
                    "Demand": d,
                    "Cumulative Load": cum_demand
                })

            st.dataframe(pd.DataFrame(table_rows), use_container_width=True)

with tab_export:
    st.markdown("### Export Optimized Routes")
    export_rows = []
    for vehicle_id, route in enumerate(solution.routes):
        if len(route) <= 2:
            continue
        for step_idx, node in enumerate(route):
            lat, lon = delivery_data.locations[node]
            export_rows.append({
                "vehicle": vehicle_id + 1,
                "stop_sequence": step_idx,
                "location_id": delivery_data.ids[node],
                "address": delivery_data.addresses[node] or "",
                "latitude": lat,
                "longitude": lon,
                "demand": delivery_data.demands[node]
            })

    if export_rows:
        export_df = pd.DataFrame(export_rows)
        st.dataframe(export_df, use_container_width=True)

        col1, col2 = st.columns(2)
        with col1:
            csv_data = export_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Download Routes as CSV",
                data=csv_data,
                file_name="optimized_routes.csv",
                mime="text/csv",
                use_container_width=True
            )
        with col2:
            raw_html = opt_map.get_root().render()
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
            map_html = raw_html.replace("</head>", f"{print_css}</head>").encode("utf-8")
            st.download_button(
                label="Download Map (HTML)",
                data=map_html,
                file_name="optimized_map.html",
                mime="text/html",
                use_container_width=True,
                help="Open this HTML file in your browser to print it as PDF or save as PNG while keeping it interactive!"
            )

    st.markdown("---")
    st.markdown("### Solution Summary")
    summary = {
        "Country": country_label,
        "Origin Depot": delivery_data.addresses[0] or delivery_data.ids[0],
        "Total Stops": total_stops,
        "Total Demand (units)": total_demand,
        "Fleet Size": num_vehicles,
        "Vehicle Capacity (units)": vehicle_capacity,
        "Naive Distance (km)": f"{naive_dist_km:,.1f}",
        "Optimized Distance (km)": f"{opt_dist_km:,.1f}",
        "Distance Saved (km)": f"{dist_saved_km:,.1f}",
        "Savings (%)": f"{savings_pct:.1f}",
        "Fuel Saved (Litres)": f"{impact.fuel_saved_litres:,.1f}",
        "CO2 Avoided (kg)": f"{impact.co2_emissions_avoided_kg:,.1f}",
        "Est. Cost Saved ($)": f"{impact.estimated_cost_saved:,.2f}",
        "Active Vehicles": active_vehicles,
        "Dropped Stops": len(solution.dropped_nodes)
    }
    st.json(summary)
