from __future__ import annotations

import hashlib
import json
from typing import Any, List, Optional, Tuple

from backend.data_loader import DeliveryData, ShipmentRecord
from backend.models import (
    DeliveryJob,
    LocationPoint,
    ProblemVariant,
    RoutingProblem,
    ShipmentPair,
    ShipmentStep,
    TimeWindow,
    VehicleSpec,
)


CURRENCY_RATES_FROM_USD: dict[str, float] = {
    "$": 1.0,
    "€": 0.92,
    "DZD": 135.0,
}


def convert_currency(amount: float, from_currency: str, to_currency: str) -> float:
    """Convert monetary values between $, €, and DZD using reference USD rates."""
    if from_currency == to_currency:
        return amount
    src_rate = CURRENCY_RATES_FROM_USD.get(from_currency, 1.0)
    dst_rate = CURRENCY_RATES_FROM_USD.get(to_currency, 1.0)
    return (amount / src_rate) * dst_rate


def format_money(amount: float, currency: str) -> str:
    """Format currency values cleanly with currency-appropriate symbol placement."""
    if currency == "DZD":
        return f"{amount:,.2f} DZD"
    return f"{currency}{amount:,.2f}"


def detect_countries(data: DeliveryData) -> List[str]:
    """Extract sorted unique country labels from loaded delivery data."""
    seen: set[str] = set()
    result: List[str] = []
    for c in getattr(data, "countries", []):
        if c and c.strip() and c.strip() not in seen:
            seen.add(c.strip())
            result.append(c.strip())
    return sorted(result)


def filter_by_country(data: DeliveryData, country: Optional[str]) -> List[int]:
    """Return row indices matching the given country, or all indices when None."""
    if country is None:
        return list(range(len(data.ids)))

    indices: List[int] = []
    for idx, c in enumerate(getattr(data, "countries", [])):
        if c and c.strip().lower() == country.lower():
            indices.append(idx)
    return indices


def recommend_fleet(total_demand: int, stop_count: int) -> Tuple[int, int]:
    """Suggest initial vehicle count and per-vehicle capacity from load distribution."""
    if stop_count <= 5:
        return 2, max(30, total_demand)
    if stop_count <= 15:
        vehicles = max(2, stop_count // 5)
        capacity = max(40, (total_demand // vehicles) + 20)
        return vehicles, capacity
    vehicles = max(3, stop_count // 7)
    capacity = max(50, (total_demand // vehicles) + 15)
    return min(vehicles, 15), min(capacity, 500)


def format_clock(seconds: int, offset_seconds: int = 0) -> str:
    """Format seconds since horizon midnight (plus optional shift offset) as HH:MM."""
    total_min = max(0, seconds + offset_seconds) // 60
    hours = (total_min // 60) % 24 if offset_seconds > 0 else total_min // 60
    minutes = total_min % 60
    return f"{hours:02d}:{minutes:02d}"


def resolve_display_clock_offset(
    result_routes: list[Any],
    has_explicit_tw: bool,
    default_start_seconds: int,
) -> int:
    """Apply display shift start offset only when routes begin at relative t=0 without time windows."""
    if has_explicit_tw or default_start_seconds <= 0:
        return 0
    for route in result_routes:
        if route.stops and route.stops[0].arrival_seconds != 0:
            return 0
    return default_start_seconds


def format_duration(seconds: int) -> str:
    """Format an elapsed duration in compact human-readable form."""
    total_min = max(0, seconds) // 60
    hours, minutes = divmod(total_min, 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m"


def parse_hhmm(raw: str) -> int:
    """Parse HH:MM clock text into seconds since midnight."""
    text = str(raw).strip()
    parts = text.split(":")
    if len(parts) != 2:
        raise ValueError(f"Expected HH:MM format, got '{raw}'.")
    hours = int(parts[0])
    minutes = int(parts[1])
    if not (0 <= hours <= 48 and 0 <= minutes < 60):
        raise ValueError(f"Time '{raw}' is out of supported 00:00-48:00 range.")
    return hours * 3600 + minutes * 60


def compute_inputs_signature(payload: dict[str, Any]) -> str:
    """Produce a deterministic SHA-256 signature for cache invalidation across reruns."""
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_problem_from_delivery_data(
    variant: ProblemVariant,
    delivery_data: DeliveryData,
    vehicles: List[VehicleSpec],
    circuity_factor: float,
    avg_speed_kmh: float,
    time_limit_seconds: int,
    allow_drops: bool,
    soft_tw_penalty: Optional[int] = None,
    depot_indices: Optional[set[int]] = None,
) -> RoutingProblem:
    """Assemble a RoutingProblem from stop-level DeliveryData and configured vehicles."""
    excluded_depots = depot_indices if depot_indices is not None else {0}

    locations = [
        LocationPoint(
            latitude=lat,
            longitude=lon,
            label=(delivery_data.addresses[idx] or delivery_data.ids[idx]),
        )
        for idx, (lat, lon) in enumerate(delivery_data.locations)
    ]

    jobs: List[DeliveryJob] = []
    has_tw = bool(delivery_data.time_windows)
    has_svc = bool(delivery_data.service_seconds)
    has_prio = bool(delivery_data.priorities)
    has_skills = bool(delivery_data.skills)

    for idx, stop_id in enumerate(delivery_data.ids):
        if idx in excluded_depots:
            continue
        tw_list = (
            [delivery_data.time_windows[idx]]
            if has_tw and delivery_data.time_windows[idx] is not None
            else []
        )
        jobs.append(
            DeliveryJob(
                id=stop_id,
                location_index=idx,
                deliveries=[delivery_data.demands[idx]],
                pickups=[0],
                service_seconds=delivery_data.service_seconds[idx] if has_svc else 0,
                time_windows=tw_list,
                skills=list(delivery_data.skills[idx]) if has_skills else [],
                priority=delivery_data.priorities[idx] if has_prio else 100,
            )
        )

    return RoutingProblem(
        variant=variant,
        locations=locations,
        vehicles=vehicles,
        jobs=jobs,
        circuity_factor=circuity_factor,
        avg_speed_kmh=avg_speed_kmh,
        time_limit_seconds=time_limit_seconds,
        allow_drops=allow_drops,
        soft_time_window_penalty=soft_tw_penalty,
    )


def build_problem_from_shipments(
    depot_location: Tuple[float, float],
    depot_label: str,
    records: List[ShipmentRecord],
    vehicles: List[VehicleSpec],
    circuity_factor: float,
    avg_speed_kmh: float,
    time_limit_seconds: int,
    allow_drops: bool,
    soft_tw_penalty: Optional[int] = None,
) -> Tuple[RoutingProblem, List[Optional[str]], List[str]]:
    """Convert ShipmentRecord pairs into a unified PDPTW RoutingProblem plus display metadata."""
    locations: List[LocationPoint] = [
        LocationPoint(latitude=depot_location[0], longitude=depot_location[1], label=depot_label)
    ]
    addresses: List[Optional[str]] = [depot_label]
    ids: List[str] = ["depot"]
    shipments: List[ShipmentPair] = []

    for rec in records:
        p_idx = len(locations)
        locations.append(
            LocationPoint(
                latitude=rec.pickup_location[0],
                longitude=rec.pickup_location[1],
                label=rec.pickup_address or f"{rec.id} (Pickup)",
            )
        )
        addresses.append(rec.pickup_address)
        ids.append(f"{rec.id}_P")

        d_idx = len(locations)
        locations.append(
            LocationPoint(
                latitude=rec.delivery_location[0],
                longitude=rec.delivery_location[1],
                label=rec.delivery_address or f"{rec.id} (Delivery)",
            )
        )
        addresses.append(rec.delivery_address)
        ids.append(f"{rec.id}_D")

        shipments.append(
            ShipmentPair(
                id=rec.id,
                pickup=ShipmentStep(
                    location_index=p_idx,
                    service_seconds=rec.pickup_service_seconds,
                    time_windows=[rec.pickup_time_window] if rec.pickup_time_window else [],
                ),
                delivery=ShipmentStep(
                    location_index=d_idx,
                    service_seconds=rec.delivery_service_seconds,
                    time_windows=[rec.delivery_time_window] if rec.delivery_time_window else [],
                ),
                amounts=[rec.amount],
                skills=list(rec.skills),
                priority=rec.priority,
            )
        )

    problem = RoutingProblem(
        variant="pdptw",
        locations=locations,
        vehicles=vehicles,
        shipments=shipments,
        circuity_factor=circuity_factor,
        avg_speed_kmh=avg_speed_kmh,
        time_limit_seconds=time_limit_seconds,
        allow_drops=allow_drops,
        soft_time_window_penalty=soft_tw_penalty,
    )
    return problem, addresses, ids


def get_demo_shipments_csv() -> bytes:
    """Return built-in Algiers pickup-and-delivery demonstration shipments CSV bytes."""
    csv_text = "\n".join(
        [
            "id,amount,pickup_latitude,pickup_longitude,pickup_address,delivery_latitude,delivery_longitude,delivery_address,pickup_tw_start,pickup_tw_end,delivery_tw_start,delivery_tw_end,pickup_service_minutes,delivery_service_minutes,skills,priority",
            "SHP-01,12,36.7538,3.0588,Port Hub Algiers,36.7753,3.0586,Bab El Oued Clinic,08:00,11:00,08:30,12:00,10,10,standard,200",
            "SHP-02,15,36.7340,3.0870,El Harrach Cold Hub,36.7485,3.0285,Hydra Pharma Depot,08:00,12:00,09:00,14:00,15,10,cold,300",
            "SHP-03,8,36.7620,3.0410,Casbah Distribution,36.7180,3.1120,Dar El Beida Logistics,09:00,13:00,10:00,16:00,5,10,standard,100",
            "SHP-04,18,36.7420,3.0710,Belouizdad Supplier,36.7680,2.9950,Cheraga Retail DC,08:30,12:30,09:30,15:30,10,15,standard,150",
        ]
    )
    return csv_text.encode("utf-8")
