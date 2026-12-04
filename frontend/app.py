from __future__ import annotations

import html
import sys
from datetime import time as dt_time
from pathlib import Path
from typing import Dict, List, Optional

sys.path.append(str(Path(__file__).parent.parent))

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from backend.analytics import compute_supply_chain_impact
from backend.data_loader import (
    DataLoadError,
    DeliveryData,
    ShipmentRecord,
    load_csv,
    load_shipments_csv,
)
from backend.models import ProblemVariant, RoutingProblem, RoutingResult, VehicleSpec
from backend.solver import VRPSolverError, compute_naive_distance, solve_routing
from frontend.components.export_view import render_export_tab
from frontend.components.fleet_editor import render_fleet_editor
from frontend.components.map_view import (
    EXPORT_TILE_ATTR,
    EXPORT_TILE_URL,
    build_naive_map,
    build_optimized_map,
    build_preview_map,
)
from frontend.components.metrics_view import (
    render_kpi_dashboard,
    render_route_details,
    render_route_legend,
)
from frontend.components.state import (
    CURRENCY_RATES_FROM_USD,
    build_problem_from_delivery_data,
    build_problem_from_shipments,
    compute_inputs_signature,
    convert_currency,
    detect_countries,
    filter_by_country,
    format_clock,
    get_demo_shipments_csv,
    recommend_fleet,
    resolve_display_clock_offset,
)

VARIANT_LABELS: Dict[str, ProblemVariant] = {
    "Auto (CVRP / VRPTW)": "auto",
    "TSP (Single Vehicle Tour)": "tsp",
    "CVRP (Capacitated Fleet)": "cvrp",
    "VRPTW (Time Windows)": "vrptw",
    "MDHVRPTW (Multi-Depot & Heterogeneous Fleet)": "mdhvrptw",
    "PDPTW (Pickup & Delivery Shipments)": "pdptw",
}

st.set_page_config(
    page_title="RouteOptim - Vehicle Routing Optimizer",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
<style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');

    :root {
        --ro-bg: #F8FAFC;
        --ro-surface: #FFFFFF;
        --ro-border: #CBD5E1;
        --ro-border-subtle: #E2E8F0;
        --ro-text: #0F172A;
        --ro-muted: #64748B;
        --ro-slate: #334155;
        --ro-green: #047857;
        --ro-accent: #1D4ED8;
    }

    html, body, [class*="css"] {
        font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        color: var(--ro-text);
    }

    .stApp {
        background-color: var(--ro-bg);
    }

    .block-container {
        padding-top: 4rem;
        padding-bottom: 2.5rem;
    }

    section[data-testid="stSidebar"] {
        background-color: var(--ro-surface);
        border-right: 1px solid var(--ro-border-subtle);
    }

    .app-header {
        padding: 0 0 1rem 0;
        border-bottom: 1px solid var(--ro-border);
        margin-bottom: 1.25rem;
    }

    .main-title {
        font-size: 1.9rem;
        font-weight: 700;
        letter-spacing: -0.025em;
        color: var(--ro-text);
        line-height: 1.15;
        margin-bottom: 0.25rem;
    }

    .main-subtitle {
        font-size: 0.94rem;
        color: var(--ro-muted);
        margin: 0;
    }

    .config-summary {
        background: var(--ro-surface);
        border: 1px solid var(--ro-border-subtle);
        border-radius: 6px;
        padding: 0.8rem 1.1rem;
        margin-bottom: 1rem;
    }

    .config-metrics {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem 1.5rem;
        font-size: 0.88rem;
        color: var(--ro-slate);
    }

    .kpi-card {
        background: var(--ro-surface);
        border: 1px solid var(--ro-border-subtle);
        border-radius: 6px;
        padding: 1rem 1.15rem;
        margin-bottom: 0.85rem;
    }

    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: var(--ro-muted);
        margin-bottom: 0.35rem;
    }

    .kpi-value {
        font-family: 'IBM Plex Mono', monospace;
        font-size: 1.45rem;
        font-weight: 600;
        color: var(--ro-text);
        line-height: 1.2;
        margin-bottom: 0.35rem;
    }

    .kpi-sub {
        font-size: 0.8rem;
        color: var(--ro-muted);
    }

    .kpi-sub-pos {
        color: var(--ro-green);
        font-weight: 600;
    }

    .route-legend {
        display: flex;
        flex-wrap: wrap;
        gap: 0.65rem 1.25rem;
        margin-bottom: 0.75rem;
        padding: 0.6rem 0.9rem;
        background: var(--ro-surface);
        border: 1px solid var(--ro-border-subtle);
        border-radius: 6px;
        font-size: 0.82rem;
        color: var(--ro-slate);
    }

    .route-legend-item {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
    }

    .route-swatch {
        width: 10px;
        height: 10px;
        border-radius: 2px;
        display: inline-block;
    }

    .stTabs [data-baseweb="tab-list"] {
        gap: 1.25rem;
        border-bottom: 1px solid var(--ro-border-subtle);
    }

    .stTabs [data-baseweb="tab"] {
        padding: 0.5rem 0.25rem;
        font-weight: 600;
        font-size: 0.88rem;
        color: var(--ro-muted);
    }

    .stTabs [aria-selected="true"] {
        color: var(--ro-text) !important;
    }

    .stTabs [data-baseweb="tab-highlight"] {
        background-color: var(--ro-accent) !important;
    }

    iframe {
        border-radius: 6px;
        border: 1px solid var(--ro-border-subtle);
    }

    .stButton > button {
        border-radius: 6px;
        font-weight: 600;
        font-size: 0.9rem;
    }
</style>
""",
    unsafe_allow_html=True,
)

st.markdown(
    """
<div class="app-header">
    <div class="main-title">RouteOptim</div>
    <p class="main-subtitle">
        Vehicle routing and fleet dispatch solver built on Google OR-Tools and OpenStreetMap.
    </p>
</div>
""",
    unsafe_allow_html=True,
)

# --- Sidebar: 1. Optimization Mode & Input ---
st.sidebar.header("1. Routing Problem & Data")
selected_mode_label = st.sidebar.selectbox(
    "Problem variant",
    options=list(VARIANT_LABELS.keys()),
    index=0,
)
variant: ProblemVariant = VARIANT_LABELS[selected_mode_label]

input_mode = st.sidebar.radio(
    "Data source",
    options=["Use built-in demo dataset", "Upload my own CSV"],
    index=0,
)

raw_bytes: Optional[bytes] = None
filename = "sample_deliveries.csv"

if variant == "pdptw":
    filename = "demo_shipments.csv"
    if input_mode == "Upload my own CSV":
        uploaded = st.sidebar.file_uploader(
            "Upload Shipments CSV (id, amount, pickup_*, delivery_*)",
            type=["csv"],
        )
        if uploaded is not None:
            raw_bytes = uploaded.getvalue()
            filename = uploaded.name
    else:
        raw_bytes = get_demo_shipments_csv()
else:
    if input_mode == "Upload my own CSV":
        uploaded = st.sidebar.file_uploader(
            "Upload CSV (id, latitude/longitude or address, demand, optional tw_start/tw_end/skills)",
            type=["csv"],
        )
        if uploaded is not None:
            raw_bytes = uploaded.getvalue()
            filename = uploaded.name
    else:
        sample_path = Path(__file__).parent.parent / "data" / "sample_deliveries.csv"
        if sample_path.exists():
            raw_bytes = sample_path.read_bytes()

if raw_bytes is None:
    st.info("Upload a CSV file or select the built-in dataset to begin.")
    st.stop()

# --- Sidebar: Supply Chain Modeling Assumptions ---
with st.sidebar.expander("Supply Chain & Cost Parameters", expanded=False):
    circuity_factor = st.number_input(
        "Road circuity factor",
        min_value=1.0,
        max_value=2.0,
        value=1.30,
        step=0.05,
        help="1.00 = straight-line Haversine; 1.25-1.35 estimates real road distance.",
    )
    avg_speed_kmh = st.number_input(
        "Average fleet speed (km/h)",
        min_value=10.0,
        max_value=120.0,
        value=40.0,
        step=5.0,
    )
    route_start_clock = st.time_input(
        "Default route start (TSP/CVRP)",
        value=dt_time(8, 0),
        help="Clock reference used for ETA display when CSV omits time windows.",
    )
    fuel_l_per_100km = st.number_input(
        "Fuel consumption (L/100km)",
        min_value=1.0,
        max_value=60.0,
        value=10.5,
        step=0.5,
    )
    co2_kg_per_litre = st.number_input(
        "CO2 factor (kg CO2/L)",
        min_value=0.5,
        max_value=5.0,
        value=2.68,
        step=0.05,
    )
    currency = st.selectbox("Currency", options=["$", "€", "DZD"], index=0)
    prev_currency = st.session_state.get("prev_currency", "$")
    if "marginal_cost_per_km" not in st.session_state:
        st.session_state.marginal_cost_per_km = 0.85
    if prev_currency != currency:
        st.session_state.marginal_cost_per_km = round(
            convert_currency(float(st.session_state.marginal_cost_per_km), prev_currency, currency),
            2,
        )
        st.session_state.prev_currency = currency

    operating_cost_per_km = st.number_input(
        f"Marginal cost per km ({currency})",
        min_value=0.05,
        max_value=100_000.0,
        step=5.0 if currency == "DZD" else 0.05,
        key="marginal_cost_per_km",
    )
    eur_to_dzd = CURRENCY_RATES_FROM_USD["DZD"] / CURRENCY_RATES_FROM_USD["€"]
    st.caption(
        f"Ref FX: 1 $ = {CURRENCY_RATES_FROM_USD['€']:.2f} € = {CURRENCY_RATES_FROM_USD['DZD']:.0f} DZD (1 € ≈ {eur_to_dzd:.2f} DZD)"
    )

with st.sidebar.expander("Solver Controls", expanded=False):
    time_limit = st.slider("Solver time budget (seconds)", min_value=1, max_value=60, value=10)
    allow_drops = st.checkbox(
        "Allow dropping infeasible tasks",
        value=True,
        help="Unassign conflicting stops rather than failing when constraints cannot be satisfied.",
    )
    use_soft_tw = st.checkbox("Use soft upper time windows", value=False)
    soft_tw_penalty = 10 if use_soft_tw else None

default_start_seconds = route_start_clock.hour * 3600 + route_start_clock.minute * 60


def _render_pre_solve_preview(
    locations: List[tuple[float, float]],
    addresses: List[Optional[str]],
    ids: List[str],
    depot_indices: List[int],
    preview_df: pd.DataFrame,
    demands: Optional[List[int]] = None,
    prompt_message: str = "Adjust parameters in the sidebar, then click Optimize Routes.",
) -> None:
    st.info(prompt_message)
    preview_map = build_preview_map(
        locations=locations,
        addresses=addresses,
        ids=ids,
        depot_indices=depot_indices,
        demands=demands,
    )
    t_map, t_data = st.tabs(["Network Preview Map", "Loaded Dataset"])
    with t_map:
        st_folium(
            preview_map,
            use_container_width=True,
            height=580,
            key="preview_map",
            returned_objects=[],
        )
    with t_data:
        st.dataframe(preview_df, use_container_width=True)


def _run_and_display(
    problem: RoutingProblem,
    addresses: List[Optional[str]],
    ids: List[str],
    depot_indices: List[int],
    demands: Optional[List[int]],
    summary_context: dict[str, object],
    compare_baseline: bool,
    naive_depot_index: int = 0,
) -> None:
    locs = [(loc.latitude, loc.longitude) for loc in problem.locations]

    signature = compute_inputs_signature(
        {
            "problem": problem.model_dump(),
            "filename": filename,
        }
    )

    if st.session_state.get("last_solve_sig") != signature:
        naive_dist_m = 0
        naive_order: List[int] = []
        if compare_baseline and len(locs) > 1:
            naive_dist_m, naive_order = compute_naive_distance(
                locs,
                depot_index=naive_depot_index,
                circuity_factor=problem.circuity_factor,
            )

        try:
            with st.spinner("Running OR-Tools solver..."):
                result = solve_routing(problem)
        except VRPSolverError as err:
            st.error(f"Routing Error: {err}")
            st.stop()

        st.session_state.last_solve_sig = signature
        st.session_state.last_result = result
        st.session_state.last_naive_dist_m = naive_dist_m
        st.session_state.last_naive_order = naive_order

    result: RoutingResult = st.session_state.last_result
    naive_dist_m: int = st.session_state.last_naive_dist_m
    naive_order: List[int] = st.session_state.last_naive_order

    naive_dist_km: Optional[float] = naive_dist_m / 1000.0 if compare_baseline else None
    opt_dist_km = result.total_distance_m / 1000.0

    fixed_fleet_cost = sum(
        v.fixed_cost
        for v, sched in zip(problem.vehicles, result.routes)
        if any(s.kind in ("job", "pickup", "delivery") for s in sched.stops)
    )
    has_explicit_fleet_rates = any(
        v.cost_per_km is not None or v.fixed_cost > 0.0 for v in problem.vehicles
    )

    has_explicit_tw = (
        any(j.time_windows for j in problem.jobs)
        or any(s.pickup.time_windows or s.delivery.time_windows for s in problem.shipments)
        or any(v.time_window is not None for v in problem.vehicles)
    )
    clock_offset_s = resolve_display_clock_offset(
        result.routes,
        has_explicit_tw=has_explicit_tw,
        default_start_seconds=default_start_seconds,
    )

    impact = compute_supply_chain_impact(
        naive_distance_km=naive_dist_km or 0.0,
        optimized_distance_km=opt_dist_km,
        fuel_consumption_l_per_100km=fuel_l_per_100km,
        co2_kg_per_litre=co2_kg_per_litre,
        operating_cost_per_km=operating_cost_per_km,
        currency=currency,
        fixed_fleet_cost=fixed_fleet_cost,
        dropped_count=len(result.dropped_ids),
        multi_depot=len(set(depot_indices)) > 1 or any(v.end_index is None for v in problem.vehicles),
        has_shipments=bool(problem.shipments),
        explicit_total_cost=result.total_cost if has_explicit_fleet_rates else None,
    )

    render_kpi_dashboard(
        result=result,
        impact=impact,
        naive_dist_km=naive_dist_km,
        fuel_l_per_100km=fuel_l_per_100km,
        circuity_factor=problem.circuity_factor,
    )

    if result.dropped_ids:
        st.warning(
            f"{len(result.dropped_ids)} task(s) could not be assigned under active fleet, skill, or time-window limits."
        )

    dropped_node_reasons: Dict[int, str] = {}
    id_to_idx = {node_id: idx for idx, node_id in enumerate(ids)}
    for dropped_id in result.dropped_ids:
        reason = result.unassigned_reasons.get(dropped_id, "Unassigned")
        if dropped_id in id_to_idx:
            dropped_node_reasons[id_to_idx[dropped_id]] = reason
        if f"{dropped_id}_P" in id_to_idx:
            dropped_node_reasons[id_to_idx[f"{dropped_id}_P"]] = f"Pickup ({dropped_id}): {reason}"
        if f"{dropped_id}_D" in id_to_idx:
            dropped_node_reasons[id_to_idx[f"{dropped_id}_D"]] = f"Delivery ({dropped_id}): {reason}"

    opt_map = build_optimized_map(
        locations=locs,
        addresses=addresses,
        ids=ids,
        result=result,
        depot_indices=depot_indices,
        demands=demands,
        dropped_node_indices=dropped_node_reasons,
        tiles="OpenStreetMap",
        clock_offset_seconds=clock_offset_s,
    )
    # Use Esri World Street Map in standalone HTML exports because tile.openstreetmap.org
    # returns 403 when opened directly via file:// in browsers.
    export_map = build_optimized_map(
        locations=locs,
        addresses=addresses,
        ids=ids,
        result=result,
        depot_indices=depot_indices,
        demands=demands,
        dropped_node_indices=dropped_node_reasons,
        tiles=EXPORT_TILE_URL,
        attr=EXPORT_TILE_ATTR,
        clock_offset_seconds=clock_offset_s,
    )

    cap_by_vehicle = {v.id: v.capacities[0] for v in problem.vehicles}
    tabs = (
        ["Optimized Routes", "Naive Baseline", "Route Details", "Export"]
        if impact.baseline_comparable and naive_order
        else ["Optimized Routes", "Route Details", "Export"]
    )
    tab_objs = st.tabs(tabs)

    with tab_objs[0]:
        render_route_legend(result=result, vehicle_capacities=cap_by_vehicle)
        st_folium(opt_map, use_container_width=True, height=720, key="opt_map", returned_objects=[])

    if impact.baseline_comparable and naive_order:
        with tab_objs[1]:
            naive_map = build_naive_map(
                locations=locs,
                addresses=addresses,
                ids=ids,
                naive_order=naive_order,
                naive_dist_km=naive_dist_km or 0.0,
                depot_index=naive_depot_index,
                demands=demands,
            )
            st_folium(naive_map, use_container_width=True, height=720, key="naive_map", returned_objects=[])
        details_tab, export_tab = tab_objs[2], tab_objs[3]
    else:
        details_tab, export_tab = tab_objs[1], tab_objs[2]

    with details_tab:
        render_route_details(
            result=result,
            addresses=addresses,
            ids=ids,
            vehicle_capacities=cap_by_vehicle,
            currency=currency,
            clock_offset_seconds=clock_offset_s,
        )

    with export_tab:
        render_export_tab(
            result=result,
            impact=impact,
            opt_map=export_map,
            locations=locs,
            addresses=addresses,
            ids=ids,
            summary_context=summary_context,
            clock_offset_seconds=clock_offset_s,
        )


# --- Branch A: Paired Shipments Workflow (PDPTW) ---
if variant == "pdptw":
    try:
        shipments_records: List[ShipmentRecord] = load_shipments_csv(raw_bytes, filename)
    except DataLoadError as err:
        st.error(f"Shipments CSV Error: {err}")
        st.stop()

    st.sidebar.header("2. PDPTW Fleet Setup")
    depot_lat = st.sidebar.number_input("Hub latitude", value=shipments_records[0].pickup_location[0], format="%.5f")
    depot_lon = st.sidebar.number_input("Hub longitude", value=shipments_records[0].pickup_location[1], format="%.5f")
    num_pdp_vehicles = int(st.sidebar.number_input("Initial vehicles", min_value=1, max_value=20, value=2))
    pdp_cap = int(st.sidebar.number_input("Default capacity", min_value=1, max_value=10000, value=40))

    try:
        vehicles = render_fleet_editor(
            num_vehicles=num_pdp_vehicles,
            default_capacity=pdp_cap,
            depot_labels={"Central Hub": 0},
            key_prefix="pdp_fleet",
            currency=currency,
            default_cost_per_km=float(operating_cost_per_km),
        )
    except ValueError as err:
        st.error(f"Fleet Configuration Error: {err}")
        st.stop()

    st.markdown(
        f"""
        <div class="config-summary">
            <div class="config-metrics">
                <span><b>Variant:</b> PDPTW</span>
                <span><b>Shipments:</b> {len(shipments_records)} paired orders</span>
                <span><b>Total Cargo:</b> {sum(r.amount for r in shipments_records)}u</span>
                <span><b>Fleet:</b> {len(vehicles)} vehicles</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    pdp_config_token = compute_inputs_signature(
        {
            "filename": filename,
            "depot": (depot_lat, depot_lon),
            "vehicles": [v.model_dump() for v in vehicles],
            "time_limit": time_limit,
            "allow_drops": allow_drops,
            "circuity": circuity_factor,
            "speed": avg_speed_kmh,
        }
    )
    if st.session_state.get("pdp_solve_sig") != pdp_config_token:
        st.session_state.pdp_solve_ready = False
        st.session_state.pdp_solve_sig = pdp_config_token

    if st.button("Optimize Shipments", type="primary", use_container_width=True):
        st.session_state.pdp_solve_ready = True

    problem, addresses, ids = build_problem_from_shipments(
        depot_location=(depot_lat, depot_lon),
        depot_label="Central Hub",
        records=shipments_records,
        vehicles=vehicles,
        circuity_factor=float(circuity_factor),
        avg_speed_kmh=float(avg_speed_kmh),
        time_limit_seconds=int(time_limit),
        allow_drops=bool(allow_drops),
        soft_tw_penalty=soft_tw_penalty,
    )

    if not st.session_state.get("pdp_solve_ready", False):
        preview_df = pd.DataFrame(
            [
                {
                    "ID": rec.id,
                    "Amount": rec.amount,
                    "Pickup": rec.pickup_address or f"{rec.pickup_location[0]:.4f}, {rec.pickup_location[1]:.4f}",
                    "Delivery": rec.delivery_address or f"{rec.delivery_location[0]:.4f}, {rec.delivery_location[1]:.4f}",
                    "Skills": ", ".join(rec.skills) or "—",
                }
                for rec in shipments_records
            ]
        )
        _render_pre_solve_preview(
            locations=[(loc.latitude, loc.longitude) for loc in problem.locations],
            addresses=addresses,
            ids=ids,
            depot_indices=[0],
            preview_df=preview_df,
            prompt_message="Review the fleet table and shipment network below, then click Optimize Shipments.",
        )
        st.stop()

    _run_and_display(
        problem=problem,
        addresses=addresses,
        ids=ids,
        depot_indices=[0],
        demands=None,
        summary_context={
            "Dataset": filename,
            "Shipments Count": len(shipments_records),
            "Fleet Vehicles": len(vehicles),
        },
        compare_baseline=False,
    )
    st.stop()


# --- Branch B: Stop-Based Routing Workflows (Auto, TSP, CVRP, VRPTW, MDHVRPTW) ---
try:
    full_data = load_csv(raw_bytes, filename)
except DataLoadError as err:
    st.error(f"CSV Loading Error: {err}")
    st.stop()

available_countries = detect_countries(full_data)
st.sidebar.header("2. Region & Depots")

if available_countries:
    selected_country: Optional[str] = st.sidebar.selectbox(
        "Routing region",
        options=available_countries,
        index=0,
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
filtered_tw = [full_data.time_windows[i] for i in valid_indices] if full_data.time_windows else []
filtered_svc = [full_data.service_seconds[i] for i in valid_indices] if full_data.service_seconds else []
filtered_prio = [full_data.priorities[i] for i in valid_indices] if full_data.priorities else []
filtered_skills = [full_data.skills[i] for i in valid_indices] if full_data.skills else []

if variant == "mdhvrptw":
    selected_depot_indices = st.sidebar.multiselect(
        "Active depots",
        options=list(range(len(filtered_ids))),
        default=[0] if len(filtered_ids) == 1 else [0, min(1, len(filtered_ids) - 1)],
        format_func=lambda i: f"{filtered_addresses[i] or filtered_ids[i]} ({filtered_ids[i]})",
    )
    if not selected_depot_indices:
        st.warning("Select at least one depot in the sidebar.")
        st.stop()
else:
    primary_depot = st.sidebar.selectbox(
        "Origin depot",
        options=list(range(len(filtered_ids))),
        format_func=lambda i: f"{filtered_addresses[i] or filtered_ids[i]} ({filtered_ids[i]})",
        index=0,
    )
    selected_depot_indices = [primary_depot]

depot_set = set(selected_depot_indices)
available_dest = [i for i in range(len(filtered_ids)) if i not in depot_set]

with st.sidebar.expander("Customize Delivery Stops", expanded=False):
    selected_dest = st.multiselect(
        "Stops to include (empty = all)",
        options=available_dest,
        default=[],
        format_func=lambda i: f"{filtered_addresses[i] or filtered_ids[i]} ({filtered_demands[i]}u)",
        placeholder="Select specific stops...",
    )

if not selected_dest:
    selected_dest = available_dest

active_indices = selected_depot_indices + selected_dest
local_depot_indices = list(range(len(selected_depot_indices)))

delivery_data = DeliveryData(
    ids=[filtered_ids[i] for i in active_indices],
    locations=[filtered_locations[i] for i in active_indices],
    demands=[
        0 if pos < len(local_depot_indices) else filtered_demands[idx]
        for pos, idx in enumerate(active_indices)
    ],
    addresses=[filtered_addresses[i] for i in active_indices],
    time_windows=[filtered_tw[i] for i in active_indices] if filtered_tw else [],
    service_seconds=[filtered_svc[i] for i in active_indices] if filtered_svc else [],
    priorities=[filtered_prio[i] for i in active_indices] if filtered_prio else [],
    skills=[filtered_skills[i] for i in active_indices] if filtered_skills else [],
)

total_stops = len(delivery_data.ids) - len(local_depot_indices)
total_demand = sum(delivery_data.demands[len(local_depot_indices):])
rec_vehicles, rec_capacity = recommend_fleet(total_demand, max(1, total_stops))

vehicles: List[VehicleSpec] = []
st.sidebar.header("3. Fleet Configuration")

if variant == "tsp":
    open_tsp = st.sidebar.checkbox("Open tour (no return to depot)", value=False)
    num_vehicles = 1
    vehicle_capacity = max(1, total_demand)
    vehicles = [
        VehicleSpec(
            id="TSP-1",
            capacities=[vehicle_capacity],
            start_index=0,
            end_index=None if open_tsp else 0,
            cost_per_km=float(operating_cost_per_km),
        )
    ]
    solve_clicked = st.sidebar.button("Optimize TSP Tour", type="primary", use_container_width=True)
elif variant == "mdhvrptw":
    num_vehicles = int(st.sidebar.number_input("Initial vehicles", min_value=1, max_value=20, value=rec_vehicles))
    vehicle_capacity = int(st.sidebar.number_input("Default capacity (units)", min_value=1, max_value=10000, value=rec_capacity))
    depot_label_map = {
        f"{delivery_data.addresses[idx] or delivery_data.ids[idx]} ({delivery_data.ids[idx]})": idx
        for idx in local_depot_indices
    }
    try:
        vehicles = render_fleet_editor(
            num_vehicles=num_vehicles,
            default_capacity=vehicle_capacity,
            depot_labels=depot_label_map,
            key_prefix="md_fleet",
            currency=currency,
            default_cost_per_km=float(operating_cost_per_km),
        )
    except ValueError as err:
        st.error(f"Fleet Configuration Error: {err}")
        st.stop()
    solve_clicked = st.button("Optimize Multi-Depot Routes", type="primary", use_container_width=True)
else:
    with st.sidebar.form("fleet_config_form"):
        num_vehicles = int(
            st.number_input("Fleet size (vehicles)", min_value=1, max_value=20, value=rec_vehicles)
        )
        vehicle_capacity = int(
            st.number_input("Vehicle capacity (units)", min_value=1, max_value=10000, value=rec_capacity)
        )
        solve_clicked = st.form_submit_button("Optimize Routes", type="primary", use_container_width=True)
    vehicles = [
        VehicleSpec(
            id=f"Vehicle {v_idx + 1}",
            capacities=[vehicle_capacity],
            start_index=0,
            end_index=0,
            cost_per_km=float(operating_cost_per_km),
        )
        for v_idx in range(num_vehicles)
    ]

total_fleet_capacity = sum(v.capacities[0] for v in vehicles)
country_label = selected_country or "All"
safe_country_label = html.escape(country_label)
safe_depot_label = html.escape(
    ", ".join(delivery_data.addresses[i] or delivery_data.ids[i] for i in local_depot_indices)
)

st.markdown(
    f"""
<div class="config-summary">
    <div class="config-metrics">
        <span><b>Region:</b> {safe_country_label}</span>
        <span><b>Depot(s):</b> {safe_depot_label}</span>
        <span><b>Stops:</b> {total_stops}</span>
        <span><b>Demand:</b> {total_demand}u</span>
        <span><b>Fleet:</b> {len(vehicles)} vehicles ({total_fleet_capacity}u total)</span>
    </div>
</div>
""",
    unsafe_allow_html=True,
)

if variant != "tsp" and total_demand > total_fleet_capacity:
    st.warning(
        f"Total fleet capacity ({total_fleet_capacity}u) is below demand ({total_demand}u). "
        "Some stops may be left unassigned."
    )

config_token = compute_inputs_signature(
    {
        "variant": variant,
        "filename": filename,
        "country": selected_country,
        "active_indices": active_indices,
        "vehicles": [v.model_dump() for v in vehicles],
        "time_limit": time_limit,
        "allow_drops": allow_drops,
        "circuity": circuity_factor,
        "speed": avg_speed_kmh,
    }
)
if st.session_state.get("stop_flow_sig") != config_token:
    st.session_state.stop_flow_ready = False
    st.session_state.stop_flow_sig = config_token

if solve_clicked:
    st.session_state.stop_flow_ready = True

if not st.session_state.get("stop_flow_ready", False):
    preview_rows = []
    for idx, stop_id in enumerate(delivery_data.ids):
        tw_val = delivery_data.time_windows[idx] if delivery_data.time_windows else None
        tw_str = (
            f"{format_clock(tw_val.start_seconds)}-{format_clock(tw_val.end_seconds)}"
            if tw_val is not None
            else "Flexible"
        )
        preview_rows.append(
            {
                "Role": "Depot" if idx in local_depot_indices else "Customer",
                "ID": stop_id,
                "Address": delivery_data.addresses[idx] or "—",
                "Demand (u)": delivery_data.demands[idx],
                "Time Window": tw_str,
                "Skills": ", ".join(delivery_data.skills[idx]) if delivery_data.skills and delivery_data.skills[idx] else "—",
            }
        )
    _render_pre_solve_preview(
        locations=delivery_data.locations,
        addresses=delivery_data.addresses,
        ids=delivery_data.ids,
        depot_indices=local_depot_indices,
        preview_df=pd.DataFrame(preview_rows),
        demands=delivery_data.demands,
    )
    st.stop()

problem = build_problem_from_delivery_data(
    variant=variant,
    delivery_data=delivery_data,
    vehicles=vehicles,
    circuity_factor=float(circuity_factor),
    avg_speed_kmh=float(avg_speed_kmh),
    time_limit_seconds=int(time_limit),
    allow_drops=bool(allow_drops),
    soft_tw_penalty=soft_tw_penalty,
    depot_indices=set(local_depot_indices),
)

_run_and_display(
    problem=problem,
    addresses=delivery_data.addresses,
    ids=delivery_data.ids,
    depot_indices=local_depot_indices,
    demands=delivery_data.demands,
    summary_context={
        "Country": country_label,
        "Total Stops": total_stops,
        "Total Demand (units)": total_demand,
        "Fleet Vehicles": len(vehicles),
        "Total Capacity (units)": total_fleet_capacity,
    },
    compare_baseline=(variant in ("auto", "cvrp", "tsp", "vrptw") and len(local_depot_indices) == 1),
    naive_depot_index=0,
)
