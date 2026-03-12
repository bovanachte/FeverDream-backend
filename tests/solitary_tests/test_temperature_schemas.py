import pytest
from datetime import datetime, timezone

from domains.temperature.schemas import (
    TemperatureBase,
    TemperatureCreate,
    TemperatureResponse,
)


@pytest.mark.solitary
def test_temperature_base_happy_path_defaults_and_fields():
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    t = TemperatureBase(
        child_id=1,
        sensor_id=10,
        value=38.3,
        recorded_at=ts,
    )

    assert t.child_id == 1
    assert t.sensor_id == 10
    assert t.value == 38.3
    assert t.recorded_at == ts
    assert t.range_status is None
    assert t.status is None


@pytest.mark.solitary
def test_temperature_base_all_fields_set():
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    t = TemperatureBase(
        child_id=2,
        sensor_id=None,
        value=39.1,
        range_status="fever",
        status="rapidly rising",
        recorded_at=ts,
    )

    assert t.child_id == 2
    assert t.sensor_id is None
    assert t.value == 39.1
    assert t.range_status == "fever"
    assert t.status == "rapidly rising"
    assert t.recorded_at == ts


@pytest.mark.solitary
def test_temperature_create_inherits_base_behavior():
    ts = datetime.now(tz=timezone.utc)

    t = TemperatureCreate(
        child_id=3,
        value=37.0,
        recorded_at=ts,
    )

    assert isinstance(t, TemperatureBase)
    assert t.child_id == 3
    assert t.value == 37.0
    assert t.recorded_at == ts


@pytest.mark.solitary
def test_temperature_base_parses_recorded_at_from_string():
    t = TemperatureBase(
        child_id=1,
        value=36.8,
        recorded_at="2025-01-01T12:00:00+00:00",
    )

    assert isinstance(t.recorded_at, datetime)
    assert t.recorded_at.year == 2025
    assert t.recorded_at.tzinfo is not None


@pytest.mark.solitary
def test_temperature_base_invalid_child_id_type_raises():
    ts = datetime.now(tz=timezone.utc)

    with pytest.raises(Exception):
        TemperatureBase(
            child_id="not-int",
            value=37.0,
            recorded_at=ts,
        )


@pytest.mark.solitary
def test_temperature_base_invalid_recorded_at_type_raises():
    with pytest.raises(Exception):
        TemperatureBase(
            child_id=1,
            value=37.0,
            recorded_at="not-a-datetime",  # niet parsebaar
        )


@pytest.mark.solitary
def test_temperature_response_from_attributes_happy_path():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 12, 5, tzinfo=timezone.utc)
    recorded = datetime(2025, 1, 1, 11, 55, tzinfo=timezone.utc)

    class FakeReading:
        def __init__(self) -> None:
            self.id = 10
            self.child_id = 4
            self.sensor_id = 2
            self.value = 38.7
            self.range_status = "fever"
            self.status = "rising"
            self.recorded_at = recorded
            self.date_created = created
            self.date_modified = modified

    obj = FakeReading()

    resp = TemperatureResponse.model_validate(obj)

    assert resp.id == 10
    assert resp.child_id == 4
    assert resp.sensor_id == 2
    assert resp.value == 38.7
    assert resp.range_status == "fever"
    assert resp.status == "rising"
    assert resp.recorded_at == recorded
    assert resp.date_created == created
    assert resp.date_modified == modified


@pytest.mark.solitary
def test_temperature_response_parses_datetime_strings():
    resp = TemperatureResponse(
        id=1,
        child_id=1,
        value=37.5,
        recorded_at="2025-01-01T12:00:00+00:00",
        date_created="2025-01-01T12:00:10+00:00",
        date_modified="2025-01-01T12:00:20+00:00",
    )

    assert isinstance(resp.recorded_at, datetime)
    assert isinstance(resp.date_created, datetime)
    assert isinstance(resp.date_modified, datetime)
    assert resp.recorded_at.year == 2025
    assert resp.recorded_at.tzinfo is not None


@pytest.mark.solitary
def test_temperature_response_missing_required_id_raises():
    created = datetime.now(tz=timezone.utc)

    class IncompleteReading:
        def __init__(self) -> None:
            self.child_id = 1
            self.value = 37.5
            self.recorded_at = created
            self.date_created = created
            self.date_modified = created

    obj = IncompleteReading()

    with pytest.raises(Exception):
        TemperatureResponse.model_validate(obj)


@pytest.mark.solitary
def test_temperature_response_invalid_value_type_raises():
    created = datetime.now(tz=timezone.utc)

    with pytest.raises(Exception):
        TemperatureResponse(
            id=5,
            child_id=1,
            value="high",
            recorded_at=created,
            date_created=created,
            date_modified=created,
        )
