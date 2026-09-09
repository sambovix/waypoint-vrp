import math
import pytest
from backend.distance_matrix import haversine, build_distance_matrix


def test_haversine_same_point() -> None:
    paris = (48.8566, 2.3522)
    assert haversine(paris, paris) == 0.0


def test_haversine_known_distance() -> None:
    # Paris (48.8566, 2.3522) to London (51.5074, -0.1278) is approx ~344 km
    paris = (48.8566, 2.3522)
    london = (51.5074, -0.1278)
    dist_km = haversine(paris, london)
    assert 340.0 <= dist_km <= 350.0


def test_build_distance_matrix_properties() -> None:
    locations = [
        (36.7538, 3.0588),  # Algiers
        (36.7650, 3.0470),  # Bab El Oued
        (36.7430, 3.0730),  # Belouizdad
    ]
    matrix = build_distance_matrix(locations)

    assert len(matrix) == 3
    assert len(matrix[0]) == 3

    # Diagonal must be 0
    for i in range(3):
        assert matrix[i][i] == 0

    # Symmetric property & positive distance
    for i in range(3):
        for j in range(3):
            assert matrix[i][j] == matrix[j][i]
            assert isinstance(matrix[i][j], int)
            if i != j:
                assert matrix[i][j] > 0
