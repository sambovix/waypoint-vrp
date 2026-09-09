import pytest
from backend.data_loader import load_csv, DataLoadError, DeliveryData


def test_load_valid_csv() -> None:
    csv_content = (
        b"id,latitude,longitude,demand,address,country\n"
        b"depot,36.7538,3.0588,0,Algiers Depot,Algeria\n"
        b"D01,36.7650,3.0470,12,Bab El Oued,Algeria\n"
        b"D02,36.7430,3.0730,8,Belouizdad,Algeria\n"
    )

    data = load_csv(csv_content, "test.csv")
    assert isinstance(data, DeliveryData)
    assert len(data.ids) == 3
    assert data.ids == ["depot", "D01", "D02"]
    assert data.demands == [0, 12, 8]
    assert data.locations[0] == (36.7538, 3.0588)
    assert data.countries == ["Algeria", "Algeria", "Algeria"]


def test_load_empty_csv() -> None:
    with pytest.raises(DataLoadError, match="empty or not a valid CSV"):
        load_csv(b"", "empty.csv")


def test_load_missing_required_column() -> None:
    # Missing 'demand'
    csv_content = (
        b"id,latitude,longitude\n"
        b"depot,36.7538,3.0588\n"
    )
    with pytest.raises(DataLoadError, match="missing required columns"):
        load_csv(csv_content, "invalid.csv")


def test_load_invalid_demand_type() -> None:
    csv_content = (
        b"id,latitude,longitude,demand\n"
        b"depot,36.7538,3.0588,zero\n"
    )
    with pytest.raises(DataLoadError, match="'demand' must be an integer"):
        load_csv(csv_content, "invalid_demand.csv")


def test_load_missing_id() -> None:
    csv_content = (
        b"id,latitude,longitude,demand\n"
        b",36.7538,3.0588,0\n"
    )
    with pytest.raises(DataLoadError, match="missing 'id' value"):
        load_csv(csv_content, "missing_id.csv")
