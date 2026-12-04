from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from backend.models import TimeWindow, VehicleSpec
from frontend.components.state import convert_currency, parse_hhmm


def build_default_fleet_df(
    num_vehicles: int,
    default_capacity: int,
    depot_options: List[str],
    default_cost_per_km: float = 0.85,
    allow_open_end: bool = False,
) -> pd.DataFrame:
    """Create initial heterogeneous fleet rows for interactive editing."""
    first_depot = depot_options[0]
    rows = []
    for idx in range(num_vehicles):
        start_choice = depot_options[idx % len(depot_options)] if len(depot_options) > 1 else first_depot
        rows.append(
            {
                "vehicle_id": f"V{idx + 1}",
                "start_depot": start_choice,
                "end_depot": "OPEN" if allow_open_end else start_choice,
                "capacity": int(default_capacity),
                "shift_start": "08:00",
                "shift_end": "18:00",
                "skills": "standard",
                "fixed_cost": 0.0,
                "cost_per_km": round(default_cost_per_km, 2),
                "speed_factor": 1.0,
            }
        )
    return pd.DataFrame(rows)


def render_fleet_editor(
    num_vehicles: int,
    default_capacity: int,
    depot_labels: Dict[str, int],
    key_prefix: str = "fleet",
    currency: str = "$",
    default_cost_per_km: float = 0.85,
) -> List[VehicleSpec]:
    """Render interactive fleet table and convert rows into validated VehicleSpec objects."""
    depot_names = list(depot_labels.keys())
    end_options = ["OPEN"] + depot_names

    st.subheader("Heterogeneous Fleet Configuration")
    st.caption(
        "Configure depot origins, return depots (or OPEN trips), capacities, shifts, skills, and vehicle costs."
    )

    signature = (num_vehicles, default_capacity, tuple(depot_names), key_prefix)
    df_key = f"{key_prefix}_df"
    curr_key = f"{key_prefix}_currency"

    if st.session_state.get(f"{key_prefix}_sig") != signature:
        st.session_state[df_key] = build_default_fleet_df(
            num_vehicles=num_vehicles,
            default_capacity=default_capacity,
            depot_options=depot_names,
            default_cost_per_km=default_cost_per_km,
        )
        st.session_state[f"{key_prefix}_sig"] = signature
        st.session_state[curr_key] = currency
    elif st.session_state.get(curr_key, currency) != currency and df_key in st.session_state:
        prev_curr = st.session_state[curr_key]
        df = st.session_state[df_key].copy()
        if "fixed_cost" in df.columns:
            df["fixed_cost"] = df["fixed_cost"].apply(
                lambda x: round(convert_currency(float(x or 0.0), prev_curr, currency), 2)
            )
        if "cost_per_km" in df.columns:
            df["cost_per_km"] = df["cost_per_km"].apply(
                lambda x: round(convert_currency(float(x or 0.0), prev_curr, currency), 2)
                if pd.notna(x)
                else x
            )
        st.session_state[df_key] = df
        st.session_state[curr_key] = currency

    cost_step = 100.0 if currency == "DZD" else 5.0
    km_step = 5.0 if currency == "DZD" else 0.05

    edited_df = st.data_editor(
        st.session_state[df_key],
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "vehicle_id": st.column_config.TextColumn("Vehicle ID", required=True),
            "start_depot": st.column_config.SelectboxColumn(
                "Start Depot", options=depot_names, required=True
            ),
            "end_depot": st.column_config.SelectboxColumn(
                "End Depot", options=end_options, required=True
            ),
            "capacity": st.column_config.NumberColumn(
                "Capacity", min_value=1, max_value=1_000_000, step=1, required=True
            ),
            "shift_start": st.column_config.TextColumn("Shift Start (HH:MM)", required=True),
            "shift_end": st.column_config.TextColumn("Shift End (HH:MM)", required=True),
            "skills": st.column_config.TextColumn(
                "Skills (;-separated)", help="Example: standard;cold"
            ),
            "fixed_cost": st.column_config.NumberColumn(
                f"Fixed Cost ({currency})", min_value=0.0, step=cost_step, format="%.2f"
            ),
            "cost_per_km": st.column_config.NumberColumn(
                f"Cost / km ({currency})", min_value=0.0, step=km_step, format="%.2f"
            ),
            "speed_factor": st.column_config.NumberColumn(
                "Speed Factor", min_value=0.2, max_value=3.0, step=0.1, format="%.2f"
            ),
        },
        key=f"{key_prefix}_editor_{currency}",
    )

    if edited_df.empty:
        raise ValueError("Fleet table must contain at least one vehicle.")

    vehicles: List[VehicleSpec] = []
    for row_idx, row in edited_df.iterrows():
        vid = str(row.get("vehicle_id", "")).strip()
        if not vid:
            raise ValueError(f"Fleet row {row_idx + 1}: 'vehicle_id' cannot be empty.")

        start_label = str(row.get("start_depot", "")).strip()
        if start_label not in depot_labels:
            raise ValueError(f"Vehicle '{vid}': unknown start depot '{start_label}'.")
        start_idx = depot_labels[start_label]

        end_label = str(row.get("end_depot", "")).strip()
        end_idx: Optional[int] = None if end_label == "OPEN" else depot_labels.get(end_label)
        if end_label != "OPEN" and end_idx is None:
            raise ValueError(f"Vehicle '{vid}': unknown end depot '{end_label}'.")

        cap_val = int(row.get("capacity", default_capacity))
        start_s = parse_hhmm(str(row.get("shift_start", "08:00")))
        end_s = parse_hhmm(str(row.get("shift_end", "18:00")))
        if end_s < start_s:
            raise ValueError(
                f"Vehicle '{vid}': shift_end ({row.get('shift_end')}) must be >= shift_start ({row.get('shift_start')})."
            )

        raw_skills = str(row.get("skills") or "")
        skills = [
            tok.strip()
            for tok in raw_skills.replace("|", ";").split(";")
            if tok.strip()
        ]
        fixed_cost = float(row.get("fixed_cost") or 0.0)
        raw_cost_km = row.get("cost_per_km")
        cost_per_km = float(raw_cost_km) if pd.notna(raw_cost_km) else None
        speed_factor = float(row.get("speed_factor") or 1.0)

        vehicles.append(
            VehicleSpec(
                id=vid,
                capacities=[cap_val],
                start_index=start_idx,
                end_index=end_idx,
                time_window=TimeWindow(start_seconds=start_s, end_seconds=end_s),
                skills=skills,
                fixed_cost=fixed_cost,
                cost_per_km=cost_per_km,
                speed_factor=speed_factor,
            )
        )

    return vehicles
