from types import SimpleNamespace
import pytest

from backend.data_loader import (
    DataLoadError,
    DeliveryData,
    ShipmentRecord,
    load_csv,
    load_shipments_csv,
)
import backend.data_loader as data_loader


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


def test_load_rejects_ragged_rows_negative_demand_and_duplicate_ids() -> None:
    ragged_extra = (
        b"id,latitude,longitude,demand\n"
        b"depot,36.7538,3.0588,0,extra_field\n"
    )
    with pytest.raises(DataLoadError, match="column count does not match"):
        load_csv(ragged_extra, "ragged.csv")

    negative = (
        b"id,latitude,longitude,demand\n"
        b"D01,36.7538,3.0588,-5\n"
    )
    with pytest.raises(DataLoadError, match="cannot be negative"):
        load_csv(negative, "negative.csv")

    duplicate = (
        b"id,latitude,longitude,demand\n"
        b"D01,36.7538,3.0588,0\n"
        b"D01,36.7650,3.0470,5\n"
    )
    with pytest.raises(DataLoadError, match="duplicate 'id'"):
        load_csv(duplicate, "dup.csv")


def test_load_optional_tw_service_priority_and_skills() -> None:
    csv_content = (
        b"id,latitude,longitude,demand,tw_start,tw_end,service_minutes,priority,skills\n"
        b"depot,36.7538,3.0588,0,,,0,100,\n"
        b"D01,36.7650,3.0470,12,08:30,11:00,15,250,cold;tail_lift\n"
    )
    data = load_csv(csv_content, "vrptw.csv")
    assert data.time_windows[0] is None
    assert data.time_windows[1] is not None
    assert data.time_windows[1].start_seconds == 8 * 3600 + 30 * 60
    assert data.time_windows[1].end_seconds == 11 * 3600
    assert data.service_seconds == [0, 900]
    assert data.priorities == [100, 250]
    assert data.skills == [[], ["cold", "tail_lift"]]


def test_load_csv_geocodes_with_mocked_nominatim(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(data_loader, "_GEOCODE_DELAY_SECONDS", 0.0)

    class StubGeocoder:
        def geocode(self, address: str, timeout: int = 10) -> SimpleNamespace:
            if "Algiers" in address:
                return SimpleNamespace(latitude=36.7538, longitude=3.0588)
            return SimpleNamespace(latitude=36.7650, longitude=3.0470)

    csv_content = (
        b"id,address,demand\n"
        b"depot,Algiers Depot,0\n"
        b"D01,Bab El Oued,10\n"
    )
    data = load_csv(csv_content, "addr.csv", geocoder=StubGeocoder())
    assert data.locations == [(36.7538, 3.0588), (36.7650, 3.0470)]


def test_load_shipments_csv_valid_and_errors() -> None:
    csv_content = (
        b"id,amount,pickup_latitude,pickup_longitude,delivery_latitude,delivery_longitude,pickup_tw_start,delivery_tw_end,skills\n"
        b"SHP-1,14,36.75,3.05,36.76,3.06,08:00,16:00,cold\n"
    )
    records = load_shipments_csv(csv_content, "shipments.csv")
    assert len(records) == 1
    assert isinstance(records[0], ShipmentRecord)
    assert records[0].amount == 14
    assert records[0].pickup_time_window is not None
    assert records[0].pickup_time_window.start_seconds == 28800
    assert records[0].delivery_time_window is not None
    assert records[0].delivery_time_window.end_seconds == 57600
    assert records[0].skills == ["cold"]

