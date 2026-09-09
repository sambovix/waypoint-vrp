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
    data = {"vehicle_capacity": "50", "num_vehicles": "2", "time_limit_seconds": "2"}

    response = client.post("/solve", files=files, data=data)
    assert response.status_code == 200
    json_data = response.json()
    assert "total_distance" in json_data
    assert "routes" in json_data
    assert "dropped_nodes" in json_data
    assert json_data["total_distance"] > 0
