from __future__ import annotations

import math
from typing import List, Tuple

EARTH_RADIUS_KM = 6_371.0


def haversine(
    origin: Tuple[float, float],
    destination: Tuple[float, float],
) -> float:
    """Return the great-circle distance in kilometres between two (lat, lon) points."""
    lat1, lon1 = math.radians(origin[0]), math.radians(origin[1])
    lat2, lon2 = math.radians(destination[0]), math.radians(destination[1])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return EARTH_RADIUS_KM * c


def build_distance_matrix(
    locations: List[Tuple[float, float]],
    circuity_factor: float = 1.0,
) -> List[List[int]]:
    """Build a symmetric integer distance matrix (metres) for (lat, lon) points.

    circuity_factor approximates road network detour relative to great-circle distance
    (1.0 for raw Haversine, typically 1.25-1.35 for road estimates).
    """
    if not math.isfinite(circuity_factor) or circuity_factor < 1.0:
        raise ValueError(
            f"circuity_factor must be finite and >= 1.0 (got {circuity_factor})."
        )

    size = len(locations)
    matrix: List[List[int]] = [[0] * size for _ in range(size)]

    for i in range(size):
        for j in range(i + 1, size):
            dist_m = int(round(haversine(locations[i], locations[j]) * 1_000 * circuity_factor))
            matrix[i][j] = dist_m
            matrix[j][i] = dist_m

    return matrix


def build_duration_matrix(
    distance_matrix_m: List[List[int]],
    avg_speed_kmh: float = 40.0,
) -> List[List[int]]:
    """Convert an integer distance matrix (metres) into travel durations (seconds)."""
    if not math.isfinite(avg_speed_kmh) or avg_speed_kmh <= 0.0:
        raise ValueError(
            f"avg_speed_kmh must be finite and > 0 (got {avg_speed_kmh})."
        )

    speed_mps = avg_speed_kmh * 1_000.0 / 3_600.0
    size = len(distance_matrix_m)
    durations: List[List[int]] = [[0] * size for _ in range(size)]

    for i in range(size):
        if len(distance_matrix_m[i]) != size:
            raise ValueError("distance_matrix_m must be square.")
        for j in range(size):
            if i == j:
                continue
            dist_m = distance_matrix_m[i][j]
            if dist_m < 0:
                raise ValueError("distance_matrix_m cannot contain negative entries.")
            durations[i][j] = int(round(dist_m / speed_mps))

    return durations
