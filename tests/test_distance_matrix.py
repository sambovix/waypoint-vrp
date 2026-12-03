import pytest

from backend.distance_matrix import (
    build_distance_matrix,
    build_duration_matrix,
    haversine,
)


def test_haversine_same_point() -> None:
    paris = (48.8566, 2.3522)
    assert haversine(paris, paris) == 0.0


def test_haversine_known_distance() -> None:
    paris = (48.8566, 2.3522)
    london = (51.5074, -0.1278)
    dist_km = haversine(paris, london)
    assert 340.0 <= dist_km <= 350.0


def test_build_distance_matrix_properties() -> None:
    locations = [
        (36.7538, 3.0588),
        (36.7650, 3.0470),
        (36.7430, 3.0730),
    ]
    matrix = build_distance_matrix(locations)

    assert len(matrix) == 3
    assert len(matrix[0]) == 3

    for i in range(3):
        assert matrix[i][i] == 0

    for i in range(3):
        for j in range(3):
            assert matrix[i][j] == matrix[j][i]
            assert isinstance(matrix[i][j], int)
            if i != j:
                assert matrix[i][j] > 0


def test_distance_circuity_and_duration_matrix() -> None:
    locations = [(36.7538, 3.0588), (36.7650, 3.0470)]
    straight = build_distance_matrix(locations, circuity_factor=1.0)
    road = build_distance_matrix(locations, circuity_factor=1.3)

    assert road[0][1] > straight[0][1]
    assert abs(road[0][1] - int(round(straight[0][1] * 1.3))) <= 1

    durations = build_duration_matrix(road, avg_speed_kmh=36.0)
    assert durations[0][0] == 0
    assert durations[0][1] == int(round(road[0][1] / 10.0))

    with pytest.raises(ValueError, match="circuity_factor"):
        build_distance_matrix(locations, circuity_factor=0.9)

    with pytest.raises(ValueError, match="avg_speed_kmh"):
        build_duration_matrix(road, avg_speed_kmh=0.0)

