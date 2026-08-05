import csv
import io
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderUnavailable


REQUIRED_COLUMNS = {"id", "demand"}
COORDINATE_COLUMNS = {"latitude", "longitude"}
ADDRESS_COLUMN = "address"

# Nominatim requires ≤ 1 req/sec — we add a small safety margin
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


def load_csv(file_content: bytes, filename: str = "upload.csv") -> DeliveryData:
    """Parse and validate a delivery CSV, geocoding addresses when needed.

    Accepted column layouts:
      • ``id, latitude, longitude, demand``  — coordinates provided
      • ``id, address, demand``              — geocoding via Nominatim

    A mix is also accepted: rows with valid lat/lon skip geocoding.
    """
    try:
        text = file_content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DataLoadError(
            f"Cannot decode '{filename}'. Please upload a UTF-8 encoded CSV file."
        )

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise DataLoadError(f"'{filename}' appears to be empty or not a valid CSV.")

    columns = {col.strip().lower() for col in reader.fieldnames}
    _validate_columns(columns, filename)

    has_coords = COORDINATE_COLUMNS.issubset(columns)
    has_address = ADDRESS_COLUMN in columns

    rows = list(reader)
    if not rows:
        raise DataLoadError(f"'{filename}' contains headers but no data rows.")

    ids: List[str] = []
    locations: List[Tuple[float, float]] = []
    demands: List[int] = []
    addresses: List[Optional[str]] = []
    countries: List[Optional[str]] = []

    geocoder: Optional[Nominatim] = None

    for row_num, row in enumerate(rows, start=2):
        clean = {k.strip().lower(): v.strip() for k, v in row.items()}

        row_id = clean.get("id", "")
        if not row_id:
            raise DataLoadError(f"Row {row_num}: missing 'id' value.")

        try:
            demand = int(clean["demand"])
        except (KeyError, ValueError):
            raise DataLoadError(
                f"Row {row_num} (id={row_id}): 'demand' must be an integer."
            )

        lat, lon = _try_parse_coordinates(clean, has_coords)

        if lat is None or lon is None:
            if not has_address or not clean.get(ADDRESS_COLUMN):
                raise DataLoadError(
                    f"Row {row_num} (id={row_id}): no valid coordinates and no address to geocode."
                )
            if geocoder is None:
                geocoder = Nominatim(user_agent="routeoptim-portfolio")
            lat, lon = _geocode_address(clean[ADDRESS_COLUMN], row_id, row_num, geocoder)

        ids.append(row_id)
        locations.append((lat, lon))
        demands.append(demand)
        addresses.append(clean.get(ADDRESS_COLUMN))
        countries.append(clean.get("country"))

    return DeliveryData(
        ids=ids,
        locations=locations,
        demands=demands,
        addresses=addresses,
        countries=countries
    )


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
    row: dict,
    has_coord_columns: bool,
) -> Tuple[Optional[float], Optional[float]]:
    """Attempt to parse lat/lon from a row. Returns (None, None) on failure."""
    if not has_coord_columns:
        return None, None

    raw_lat = row.get("latitude", "")
    raw_lon = row.get("longitude", "")

    if not raw_lat or not raw_lon:
        return None, None

    try:
        lat = float(raw_lat)
        lon = float(raw_lon)
    except ValueError:
        return None, None

    if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        return None, None

    return lat, lon


def _geocode_address(
    address: str,
    row_id: str,
    row_num: int,
    geocoder: Nominatim,
) -> Tuple[float, float]:
    """Geocode a single address via Nominatim, respecting rate limits."""
    time.sleep(_GEOCODE_DELAY_SECONDS)

    try:
        location = geocoder.geocode(address, timeout=10)
    except (GeocoderTimedOut, GeocoderUnavailable) as exc:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): geocoding failed for '{address}' — {exc}"
        )

    if location is None:
        raise DataLoadError(
            f"Row {row_num} (id={row_id}): address '{address}' could not be geocoded. "
            f"Please provide latitude/longitude instead."
        )

    return location.latitude, location.longitude
