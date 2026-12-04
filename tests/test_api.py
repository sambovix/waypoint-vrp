import io

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_api_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_solve_endpoint() -> None:
    csv_data = (
        "id,latitude,longitude,demand\n"
        "depot,36.7538,3.0588,0\n"
        "D01,36.7650,3.0470,10\n"
        "D02,36.7430,3.0730,15\n"
    )
    files = {"file": ("test.csv", io.BytesIO(csv_data.encode("utf-8")), "text/csv")}
    data = {"vehicle_capacity": "50", "num_vehicles": "2", "time_limit_seconds": "1"}

    response = client.post("/solve", files=files, data=data)
    assert response.status_code == 200
    json_data = response.json()
    assert "total_distance" in json_data
    assert "routes" in json_data
    assert "dropped_nodes" in json_data
    assert json_data["total_distance"] > 0


def test_api_solve_rejects_invalid_inputs() -> None:
    bad_csv = "id,latitude,longitude,demand\nD01,36.75,3.05,-5\n"
    files = {"file": ("bad.csv", io.BytesIO(bad_csv.encode("utf-8")), "text/csv")}
    r_bad_csv = client.post(
        "/solve",
        files=files,
        data={"vehicle_capacity": "50", "num_vehicles": "1", "time_limit_seconds": "1"},
    )
    assert r_bad_csv.status_code == 400

    valid_csv = "id,latitude,longitude,demand\ndepot,36.75,3.05,0\nD01,36.76,3.06,5\n"
    files_ok = {"file": ("ok.csv", io.BytesIO(valid_csv.encode("utf-8")), "text/csv")}
    r_zero_cap = client.post(
        "/solve",
        files=files_ok,
        data={"vehicle_capacity": "0", "num_vehicles": "1", "time_limit_seconds": "1"},
    )
    assert r_zero_cap.status_code == 422


def test_api_optimize_multi_variant_json() -> None:
    payload = {
        "locations": [
            {"latitude": 36.7538, "longitude": 3.0588, "label": "Depot A"},
            {"latitude": 36.7300, "longitude": 3.1000, "label": "Depot B"},
            {"latitude": 36.7650, "longitude": 3.0470, "label": "Client 1"},
            {"latitude": 36.7430, "longitude": 3.0730, "label": "Client 2"},
        ],
        "vehicles": [
            {
                "id": "ColdTruck",
                "capacities": [40],
                "start_index": 0,
                "end_index": 0,
                "skills": ["cold"],
            },
            {
                "id": "VanB",
                "capacities": [40],
                "start_index": 1,
                "end_index": 1,
                "skills": ["dry"],
            },
        ],
        "shipments": [
            {
                "id": "S1",
                "pickup": {"location_index": 2, "service_seconds": 300},
                "delivery": {"location_index": 3, "service_seconds": 300},
                "amounts": [15],
                "skills": ["cold"],
            }
        ],
        "time_limit_seconds": 1,
    }
    response = client.post("/optimize", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["variant_resolved"] == "pdptw"
    assert body["dropped_ids"] == []
    cold_route = next(r for r in body["routes"] if r["vehicle_id"] == "ColdTruck")
    assert [s["kind"] for s in cold_route["stops"]] == ["start", "pickup", "delivery", "end"]

