import pytest
from datetime import datetime, timezone

from domains.sensors.schemas import (
    SensorBase,
    SensorCreate,
    SensorUpdate,
    SensorResponse,
)


@pytest.mark.solitary
def test_sensor_base_defaults_and_fields():
    s = SensorBase(
        name="Sensor A",
        hardware_id="ABC123",
    )

    assert s.name == "Sensor A"
    assert s.hardware_id == "ABC123"
    assert s.placement is None
    assert s.is_active is True
    assert s.child_id is None

    s2 = SensorBase(
        name="Sensor B",
        hardware_id="XYZ999",
        placement="Romper torso",
        is_active=False,
        child_id=42,
    )

    assert s2.placement == "Romper torso"
    assert s2.is_active is False
    assert s2.child_id == 42


@pytest.mark.solitary
def test_sensor_create_inherits_base_behavior():
    s = SensorCreate(
        name="Sensor C",
        hardware_id="HW-001",
    )

    assert isinstance(s, SensorBase)
    assert s.name == "Sensor C"
    assert s.hardware_id == "HW-001"
    assert s.is_active is True


@pytest.mark.solitary
def test_sensor_update_exclude_unset_behavior():
    u = SensorUpdate(
        name="New Name",
        is_active=False,
    )

    data = u.model_dump(exclude_unset=True)

    assert data == {
        "name": "New Name",
        "is_active": False,
    }
    assert "placement" not in data
    assert "child_id" not in data


@pytest.mark.solitary
def test_sensor_update_all_fields_set_to_none_are_included():
    u = SensorUpdate(
        name=None,
        placement=None,
        is_active=None,
        child_id=None,
    )

    data = u.model_dump(exclude_unset=True)

    assert set(data.keys()) == {"name", "placement", "is_active", "child_id"}
    assert all(value is None for value in data.values())


@pytest.mark.solitary
def test_sensor_response_from_attributes_happy_path():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    class FakeSensor:
        def __init__(self) -> None:
            self.id = 1
            self.name = "Sensor A"
            self.hardware_id = "ABC123"
            self.placement = "Romper torso"
            self.is_active = True
            self.child_id = 10
            self.date_created = created
            self.date_modified = modified

    obj = FakeSensor()

    resp = SensorResponse.model_validate(obj)

    assert resp.id == 1
    assert resp.name == "Sensor A"
    assert resp.hardware_id == "ABC123"
    assert resp.placement == "Romper torso"
    assert resp.is_active is True
    assert resp.child_id == 10
    assert resp.date_created == created
    assert resp.date_modified == modified


@pytest.mark.solitary
def test_sensor_response_parses_datetime_strings():
    resp = SensorResponse(
        id=2,
        name="Sensor B",
        hardware_id="XYZ999",
        date_created="2025-01-01T12:00:00+00:00",
        date_modified="2025-01-01T13:00:00+00:00",
    )

    assert isinstance(resp.date_created, datetime)
    assert isinstance(resp.date_modified, datetime)
    assert resp.date_created.year == 2025
    assert resp.date_created.tzinfo is not None


@pytest.mark.solitary
def test_sensor_response_missing_required_id_raises():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    class IncompleteSensor:
        def __init__(self) -> None:
            self.name = "Sensor A"
            self.hardware_id = "ABC123"
            self.date_created = created
            self.date_modified = created

    obj = IncompleteSensor()

    with pytest.raises(Exception):
        SensorResponse.model_validate(obj)


@pytest.mark.solitary
def test_sensor_response_invalid_child_id_type_raises():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    with pytest.raises(Exception):
        SensorResponse(
            id=3,
            name="Sensor C",
            hardware_id="HW-003",
            child_id="not-int",
            date_created=created,
            date_modified=created,
        )
