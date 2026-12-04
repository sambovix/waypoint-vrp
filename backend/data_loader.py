from __future__ import annotations

import csv
import io
import math
import time
from dataclasses import dataclass, field
from typing import Any, List, Optional, Set, Tuple

from geopy.exc import GeocoderTimedOut, GeocoderUnavailable
from geopy.geocoders import Nominatim

from backend.models import TimeWindow

REQUIRED_COLUMNS = {"id", "demand"}
COORDINATE_COLUMNS = {"latitude", "longitude"}
ADDRESS_COLUMN = "address"
SHIPMENT_REQUIRED_COLUMNS = {"id", "amount"}
SHIPMENT_PICKUP_COORDS = {"pickup_latitude", "pickup_longitude"}
SHIPMENT_DELIVERY_COORDS = {"delivery_latitude", "delivery_longitude"}
MAX_CSV_BYTES = 10 * 1024 * 1024
DEFAULT_HORIZON_SECONDS = 86_400

# Nominatim policy requires <= 1 req/sec
_GEOCODE_DELAY_SECONDS = 1.1


class DataLoadError(Exception):
    """Raised when the input CSV is malformed or missing required data."""


@dataclass
class DeliveryData:
    """Validated delivery dataset ready for the solver."""

    ids: List[str]
    locations: List[Tuple[float, float]]
    demands: List[int]
    addresses: List[Optional[str]] = field(default_factory=list)
    countries: List[Optional[str]] = field(default_factory=list)
    time_windows: List[Optional[TimeWindow]] = field(default_factory=list)
    service_seconds: List[int] = field(default_factory=list)
    priorities: List[int] = field(default_factory=list)
    skills: List[List[str]] = field(default_factory=list)


@dataclass
class ShipmentRecord:
    """Single validated pickup-delivery shipment parsed from CSV."""

    id: str
    amount: int
    pickup_location: Tuple[float, float]
    delivery_location: Tuple[float, float]
    pickup_address: Optional[str] = None
    delivery_address: Optional[str] = None
    pickup_time_window: Optional[TimeWindow] = None
    delivery_time_window: Optional[TimeWindow] = None
    pickup_service_seconds: int = 0
    delivery_service_seconds: int = 0
    priority: int = 100
    skills: List[str] = field(default_factory=list)


def _read_csv_rows(
    file_content: bytes, filename: str
) -> Tuple[Set[str], List[dict[str, str]]]:
    """Decode UTF-8 CSV bytes and verify headers and row column alignment."""
    if len(file_content) > MAX_CSV_BYTES:
        raise DataLoadError(
            f"'{filename}' exceeds the maximum supported size of {MAX_CSV_BYTES // (1024 * 1024)} MB."
        )

    try:
        text = file_content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DataLoadError(
            f"Cannot decode '{filename}'. Please upload a UTF-8 encoded CSV file."
        ) from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise DataLoadError(f"'{filename}' appears to be empty or not a valid CSV.")

    normalized_headers = [(col or "").strip().lower() for col in reader.fieldnames]
    if any(not col for col in normalized_headers):
        raise DataLoadError(f"'{filename}' contains an empty header column name.")
    if len(set(normalized_headers)) != len(normalized_headers):
        raise DataLoadError(f"'{filename}' contains duplicate header column names.")

    rows = list(reader)
    if not rows:
        raise DataLoadError(f"'{filename}' contains headers but no data rows.")

    cleaned_rows: List[dict[str, str]] = []
    for row_num, row in enumerate(rows, start=2):
        # DictReader maps trailing extra columns to None key and missing columns to None value.
        if None in row or any(v is None for v in row.values()):
            raise DataLoadError(
                f"Row {row_num}: column count does not match CSV header."
            )
        cleaned_rows.append(
            {k.strip().lower(): v.strip() for k, v in row.items() if k is not None}
        )

    return set(normalized_headers), cleaned_rows


def _parse_time_value(
    raw_value: str, row_num: int, row_id: str, column_name: str
) -> int:
    """Parse HH:MM, HH:MM:SS, or bare integer minutes into seconds."""
    if ":" in raw_value:
        parts = raw_value.split(":")
        if len(parts) not in (2, 3):
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): invalid time '{raw_value}' in '{column_name}'."
            )
        try:
            hours = int(parts[0])
            minutes = int(parts[1])
            seconds = int(parts[2]) if len(parts) == 3 else 0
        except ValueError as exc:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): invalid time '{raw_value}' in '{column_name}'."
            ) from exc
        if hours < 0 or not (0 <= minutes < 60) or not (0 <= seconds < 60):
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): out-of-range time '{raw_value}' in '{column_name}'."
            )
        total = hours * 3600 + minutes * 60 + seconds
    else:
        try:
            minutes_val = int(raw_value)
        except ValueError as exc:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): '{column_name}' must be HH:MM or integer minutes."
            ) from exc
        if minutes_val < 0:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): '{column_name}' cannot be negative."
            )
        total = minutes_val * 60

    if total > 604_800:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): '{column_name}' exceeds 7-day planning horizon."
        )
    return total


def _parse_optional_time_window(
    row: dict[str, str],
    start_col: str,
    end_col: str,
    row_num: int,
    row_id: str,
) -> Optional[TimeWindow]:
    """Build a TimeWindow from optional start/end columns if at least one is populated."""
    raw_start = row.get(start_col, "")
    raw_end = row.get(end_col, "")
    if not raw_start and not raw_end:
        return None

    start_s = (
        _parse_time_value(raw_start, row_num, row_id, start_col) if raw_start else 0
    )
    end_s = (
        _parse_time_value(raw_end, row_num, row_id, end_col)
        if raw_end
        else max(DEFAULT_HORIZON_SECONDS, start_s)
    )
    if end_s < start_s:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): '{end_col}' must be >= '{start_col}'."
        )
    return TimeWindow(start_seconds=start_s, end_seconds=end_s)


def _parse_optional_service_seconds(
    raw_value: str, row_num: int, row_id: str, column_name: str
) -> int:
    if not raw_value:
        return 0
    try:
        minutes_val = float(raw_value)
    except ValueError as exc:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): '{column_name}' must be a non-negative number."
        ) from exc
    if not math.isfinite(minutes_val) or minutes_val < 0.0:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): '{column_name}' cannot be negative."
        )
    return round(minutes_val * 60.0)


def _parse_optional_priority(raw_value: str, row_num: int, row_id: str) -> int:
    if not raw_value:
        return 100
    try:
        priority = int(raw_value)
    except ValueError as exc:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): 'priority' must be an integer."
        ) from exc
    if not (1 <= priority <= 10_000):
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): 'priority' must be between 1 and 10000."
        )
    return priority


def _parse_skills(raw_value: str) -> List[str]:
    if not raw_value:
        return []
    normalized = raw_value.replace("|", ";")
    seen: set[str] = set()
    skills: List[str] = []
    for token in normalized.split(";"):
        item = token.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            skills.append(item)
    return skills


def load_csv(
    file_content: bytes,
    filename: str = "upload.csv",
    geocoder: Optional[Any] = None,
) -> DeliveryData:
    """Parse and validate a delivery CSV, supporting optional TW/service/skills columns."""
    columns, rows = _read_csv_rows(file_content, filename)
    _validate_columns(columns, filename)

    has_coords = COORDINATE_COLUMNS.issubset(columns)
    has_address = ADDRESS_COLUMN in columns

    ids: List[str] = []
    seen_ids: set[str] = set()
    locations: List[Tuple[float, float]] = []
    demands: List[int] = []
    addresses: List[Optional[str]] = []
    countries: List[Optional[str]] = []
    time_windows: List[Optional[TimeWindow]] = []
    service_seconds: List[int] = []
    priorities: List[int] = []
    skills: List[List[str]] = []

    active_geocoder: Optional[Any] = geocoder

    for row_num, clean in enumerate(rows, start=2):
        row_id = clean.get("id", "")
        if not row_id:
            raise DataLoadError(f"Row {row_num}: missing 'id' value.")
        if row_id in seen_ids:
            raise DataLoadError(f"Row {row_num}: duplicate 'id' value '{row_id}'.")
        seen_ids.add(row_id)

        try:
            demand = int(clean["demand"])
        except (KeyError, ValueError) as exc:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): 'demand' must be an integer."
            ) from exc
        if demand < 0:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): 'demand' cannot be negative ({demand})."
            )

        lat, lon = _try_parse_coordinates(
            clean, has_coords, "latitude", "longitude", row_num, row_id
        )

        if lat is None or lon is None:
            if not has_address or not clean.get(ADDRESS_COLUMN):
                raise DataLoadError(
                    f"Row {row_num} (id={row_id}): no valid coordinates and no address to geocode."
                )
            if active_geocoder is None:
                active_geocoder = Nominatim(user_agent="routeoptim-portfolio")
            lat, lon = _geocode_address(
                clean[ADDRESS_COLUMN], row_id, row_num, active_geocoder
            )

        tw = _parse_optional_time_window(clean, "tw_start", "tw_end", row_num, row_id)
        svc_s = _parse_optional_service_seconds(
            clean.get("service_minutes", ""), row_num, row_id, "service_minutes"
        )
        priority = _parse_optional_priority(clean.get("priority", ""), row_num, row_id)
        row_skills = _parse_skills(clean.get("skills", ""))

        ids.append(row_id)
        locations.append((lat, lon))
        demands.append(demand)
        addresses.append(clean.get(ADDRESS_COLUMN) or None)
        countries.append(clean.get("country") or None)
        time_windows.append(tw)
        service_seconds.append(svc_s)
        priorities.append(priority)
        skills.append(row_skills)

    return DeliveryData(
        ids=ids,
        locations=locations,
        demands=demands,
        addresses=addresses,
        countries=countries,
        time_windows=time_windows,
        service_seconds=service_seconds,
        priorities=priorities,
        skills=skills,
    )


def load_shipments_csv(
    file_content: bytes,
    filename: str = "shipments.csv",
    geocoder: Optional[Any] = None,
) -> List[ShipmentRecord]:
    """Parse and validate paired pickup-and-delivery shipments from CSV."""
    columns, rows = _read_csv_rows(file_content, filename)

    missing_req = SHIPMENT_REQUIRED_COLUMNS - columns
    if missing_req:
        raise DataLoadError(
            f"'{filename}' is missing required shipment columns: {', '.join(sorted(missing_req))}."
        )

    has_pickup_coords = SHIPMENT_PICKUP_COORDS.issubset(columns)
    has_pickup_addr = "pickup_address" in columns
    if not has_pickup_coords and not has_pickup_addr:
        raise DataLoadError(
            f"'{filename}' must include (pickup_latitude, pickup_longitude) or pickup_address."
        )

    has_delivery_coords = SHIPMENT_DELIVERY_COORDS.issubset(columns)
    has_delivery_addr = "delivery_address" in columns
    if not has_delivery_coords and not has_delivery_addr:
        raise DataLoadError(
            f"'{filename}' must include (delivery_latitude, delivery_longitude) or delivery_address."
        )

    records: List[ShipmentRecord] = []
    seen_ids: set[str] = set()
    active_geocoder: Optional[Any] = geocoder

    for row_num, clean in enumerate(rows, start=2):
        row_id = clean.get("id", "")
        if not row_id:
            raise DataLoadError(f"Row {row_num}: missing 'id' value.")
        if row_id in seen_ids:
            raise DataLoadError(f"Row {row_num}: duplicate 'id' value '{row_id}'.")
        seen_ids.add(row_id)

        try:
            amount = int(clean["amount"])
        except (KeyError, ValueError) as exc:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): 'amount' must be an integer."
            ) from exc
        if amount < 0:
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): 'amount' cannot be negative ({amount})."
            )

        p_lat, p_lon = _try_parse_coordinates(
            clean, has_pickup_coords, "pickup_latitude", "pickup_longitude", row_num, row_id
        )
        if p_lat is None or p_lon is None:
            p_addr = clean.get("pickup_address", "")
            if not has_pickup_addr or not p_addr:
                raise DataLoadError(
                    f"Row {row_num} (id={row_id}): missing pickup coordinates and pickup_address."
                )
            if active_geocoder is None:
                active_geocoder = Nominatim(user_agent="routeoptim-portfolio")
            p_lat, p_lon = _geocode_address(p_addr, row_id, row_num, active_geocoder)

        d_lat, d_lon = _try_parse_coordinates(
            clean, has_delivery_coords, "delivery_latitude", "delivery_longitude", row_num, row_id
        )
        if d_lat is None or d_lon is None:
            d_addr = clean.get("delivery_address", "")
            if not has_delivery_addr or not d_addr:
                raise DataLoadError(
                    f"Row {row_num} (id={row_id}): missing delivery coordinates and delivery_address."
                )
            if active_geocoder is None:
                active_geocoder = Nominatim(user_agent="routeoptim-portfolio")
            d_lat, d_lon = _geocode_address(d_addr, row_id, row_num, active_geocoder)

        records.append(
            ShipmentRecord(
                id=row_id,
                amount=amount,
                pickup_location=(p_lat, p_lon),
                delivery_location=(d_lat, d_lon),
                pickup_address=clean.get("pickup_address") or None,
                delivery_address=clean.get("delivery_address") or None,
                pickup_time_window=_parse_optional_time_window(
                    clean, "pickup_tw_start", "pickup_tw_end", row_num, row_id
                ),
                delivery_time_window=_parse_optional_time_window(
                    clean, "delivery_tw_start", "delivery_tw_end", row_num, row_id
                ),
                pickup_service_seconds=_parse_optional_service_seconds(
                    clean.get("pickup_service_minutes", ""),
                    row_num,
                    row_id,
                    "pickup_service_minutes",
                ),
                delivery_service_seconds=_parse_optional_service_seconds(
                    clean.get("delivery_service_minutes", ""),
                    row_num,
                    row_id,
                    "delivery_service_minutes",
                ),
                priority=_parse_optional_priority(clean.get("priority", ""), row_num, row_id),
                skills=_parse_skills(clean.get("skills", "")),
            )
        )

    return records


def _validate_columns(columns: set, filename: str) -> None:
    """Ensure the CSV has at least the required columns plus coordinates or addresses."""
    missing_required = REQUIRED_COLUMNS - columns
    if missing_required:
        raise DataLoadError(
            f"'{filename}' is missing required columns: {', '.join(sorted(missing_required))}. "
            f"Expected at minimum: id, demand."
        )

    has_coords = COORDINATE_COLUMNS.issubset(columns)
    has_address = ADDRESS_COLUMN in columns

    if not has_coords and not has_address:
        raise DataLoadError(
            f"'{filename}' must contain either (latitude, longitude) columns "
            f"or an 'address' column for geocoding."
        )


def _try_parse_coordinates(
    row: dict[str, str],
    has_coord_columns: bool,
    lat_col: str,
    lon_col: str,
    row_num: int,
    row_id: str,
) -> Tuple[Optional[float], Optional[float]]:
    """Parse coordinate pair when provided; return (None, None) when both fields are blank."""
    if not has_coord_columns:
        return None, None

    raw_lat = row.get(lat_col, "")
    raw_lon = row.get(lon_col, "")

    if not raw_lat and not raw_lon:
        return None, None

    if not raw_lat or not raw_lon:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): partial coordinates provided; both '{lat_col}' and '{lon_col}' are required."
        )

    try:
        lat = float(raw_lat)
        lon = float(raw_lon)
    except ValueError as exc:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): '{lat_col}' and '{lon_col}' must be valid numbers."
        ) from exc

    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): '{lat_col}' and '{lon_col}' must be finite numbers."
        )

    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): coordinates ({lat}, {lon}) out of valid range."
        )

    return lat, lon


def _geocode_address(
    address: str,
    row_id: str,
    row_num: int,
    geocoder: Any,
) -> Tuple[float, float]:
    """Geocode a single address via Nominatim, respecting rate limits."""
    time.sleep(_GEOCODE_DELAY_SECONDS)

    try:
        location = geocoder.geocode(address, timeout=10)
    except (GeocoderTimedOut, GeocoderUnavailable) as exc:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): geocoding failed for '{address}': {exc}"
        ) from exc

    if location is None:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): address '{address}' could not be geocoded. "
            f"Please provide latitude/longitude instead."
        )

    return location.latitude, location.longitude
