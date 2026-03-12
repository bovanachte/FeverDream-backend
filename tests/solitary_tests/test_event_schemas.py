import pytest
from datetime import datetime, timezone
from typing import Any

from domains.events.schemas import (
    EventBase,
    EventCreate,
    EventUpdate,
    EventResponse,
)


@pytest.mark.solitary
def test_event_create_happy_path_minimal():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    event = EventCreate(
        child_id=1,
        type="medication",
        occurred_at=now,
    )

    assert event.child_id == 1
    assert event.type == "medication"
    assert event.occurred_at == now
    assert event.description is None
    assert event.temperature is None
    assert event.medication_name is None
    assert event.medication_dose is None
    assert event.seizure_duration_sec is None


@pytest.mark.solitary
def test_event_create_full_medication_fields():
    now = datetime(2025, 1, 1, 8, 30, tzinfo=timezone.utc)

    event = EventCreate(
        child_id=2,
        type="medication",
        occurred_at=now,
        description="Paracetamol given",
        temperature=38.5,
        medication_name="Paracetamol",
        medication_dose="250mg",
    )

    assert event.child_id == 2
    assert event.type == "medication"
    assert event.description == "Paracetamol given"
    assert event.temperature == 38.5
    assert event.medication_name == "Paracetamol"
    assert event.medication_dose == "250mg"
    assert event.seizure_duration_sec is None


@pytest.mark.solitary
def test_event_create_rejects_invalid_type_literal():
    now = datetime.now(tz=timezone.utc)

    with pytest.raises(Exception):
        EventCreate(
            child_id=1,
            type="other",  # niet in Literal["medication","seizure","note"]
            occurred_at=now,
        )


@pytest.mark.solitary
def test_event_create_rejects_invalid_child_id_type():
    now = datetime.now(tz=timezone.utc)

    with pytest.raises(Exception):
        EventCreate(
            child_id="not-int",  # type: ignore[arg-type]
            type="note",
            occurred_at=now,
        )


@pytest.mark.solitary
def test_event_create_parses_occurred_at_from_string():
    event = EventCreate(
        child_id=1,
        type="note",
        occurred_at="2025-01-01T12:00:00+00:00",
    )

    assert isinstance(event.occurred_at, datetime)
    assert event.occurred_at.year == 2025
    assert event.occurred_at.month == 1
    assert event.occurred_at.tzinfo is not None


@pytest.mark.solitary
def test_event_update_exclude_unset_behavior():
    update = EventUpdate(
        description="updated description",
        temperature=37.8,
        # andere velden niet gezet
    )

    data = update.model_dump(exclude_unset=True)

    assert data == {
        "description": "updated description",
        "temperature": 37.8,
    }
    assert "medication_name" not in data
    assert "occurred_at" not in data


@pytest.mark.solitary
def test_event_update_all_fields_set_to_none_are_included_when_set():
    update = EventUpdate(
        description=None,
        temperature=None,
        medication_name=None,
        medication_dose=None,
        seizure_duration_sec=None,
        occurred_at=None,
    )

    data = update.model_dump(exclude_unset=True)

    # Alles expliciet gezet, dus alle keys aanwezig (met None)
    assert set(data.keys()) == {
        "description",
        "temperature",
        "medication_name",
        "medication_dose",
        "seizure_duration_sec",
        "occurred_at",
    }
    assert all(value is None for value in data.values())


@pytest.mark.solitary
def test_event_response_from_attributes_happy_path():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = datetime(2025, 1, 1, 12, 5, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 12, 10, tzinfo=timezone.utc)

    class FakeEvent:
        def __init__(self) -> None:
            self.id = 10
            self.child_id = 3
            self.type = "seizure"
            self.occurred_at = now
            self.description = "Seizure observed"
            self.temperature = 39.1
            self.medication_name = None
            self.medication_dose = None
            self.seizure_duration_sec = 45
            self.date_created = created
            self.date_modified = modified

    obj = FakeEvent()

    event = EventResponse.model_validate(obj)

    assert event.id == 10
    assert event.child_id == 3
    assert event.type == "seizure"
    assert event.occurred_at == now
    assert event.description == "Seizure observed"
    assert event.temperature == 39.1
    assert event.seizure_duration_sec == 45
    assert event.date_created == created
    assert event.date_modified == modified


@pytest.mark.solitary
def test_event_response_missing_required_field_raises():
    now = datetime.now(tz=timezone.utc)
    created = now
    modified = now

    class IncompleteEvent:
        # laat id weg
        def __init__(self) -> None:
            self.child_id = 1
            self.type = "note"
            self.occurred_at = now
            self.description = "Note"
            self.temperature = None
            self.medication_name = None
            self.medication_dose = None
            self.seizure_duration_sec = None
            self.date_created = created
            self.date_modified = modified

    obj = IncompleteEvent()

    with pytest.raises(Exception):
        EventResponse.model_validate(obj)
