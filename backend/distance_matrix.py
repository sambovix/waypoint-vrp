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
) -> List[List[int]]:
    """Build a symmetric distance matrix (in metres) for a list of (lat, lon) points.

    OR-Tools requires integer distances, so values are rounded to the nearest metre.
    """
    size = len(locations)
    matrix: List[List[int]] = [[0] * size for _ in range(size)]

    for i in range(size):
        for j in range(i + 1, size):
            dist_m = int(round(haversine(locations[i], locations[j]) * 1_000))
            matrix[i][j] = dist_m
            matrix[j][i] = dist_m

    return matrix
