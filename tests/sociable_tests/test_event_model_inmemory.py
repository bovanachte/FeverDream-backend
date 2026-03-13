# tests/sociable_tests/test_event_model_inmemory.py

import pytest
from datetime import datetime, timedelta, timezone
from typing import Optional, List

from domains.events.models import Event


class InMemoryEventRepo:
    """
    Eenvoudige in‑memory repository rond het Event‑model.
    Sociable: echte Event‑instanties, meerdere records, filteren/sorteren.
    """

    def __init__(self):
        self._events: dict[int, Event] = {}
        self._next_id = 1

    def create(
        self,
        *,
        child_id: int,
        type: str,
        occurred_at: datetime,
        description: Optional[str] = None,
        temperature: Optional[float] = None,
        medication_name: Optional[str] = None,
        medication_dose: Optional[str] = None,
        seizure_duration_sec: Optional[int] = None,
    ) -> Event:
        ev = Event(
            id=self._next_id,
            child_id=child_id,
            type=type,
            description=description,
            occurred_at=occurred_at,
            temperature=temperature,
            medication_name=medication_name,
            medication_dose=medication_dose,
            seizure_duration_sec=seizure_duration_sec,
        )
        self._events[self._next_id] = ev
        self._next_id += 1
        return ev

    def get(self, event_id: int) -> Optional[Event]:
        return self._events.get(event_id)

    def list_for_child(
        self,
        child_id: int,
        limit: int = 100,
    ) -> List[Event]:
        items = [e for e in self._events.values() if e.child_id == child_id]
        items.sort(key=lambda e: e.occurred_at, reverse=True)
        return items[:limit]

    def update(
        self,
        event_id: int,
        *,
        type: Optional[str] = None,
        description: Optional[str] = None,
        occurred_at: Optional[datetime] = None,
        temperature: Optional[float] = None,
        medication_name: Optional[str] = None,
        medication_dose: Optional[str] = None,
        seizure_duration_sec: Optional[int] = None,
    ) -> Optional[Event]:
        ev = self._events.get(event_id)
        if not ev:
            return None

        if type is not None:
            ev.type = type
        if description is not None:
            ev.description = description
        if occurred_at is not None:
            ev.occurred_at = occurred_at
        if temperature is not None:
            ev.temperature = temperature
        if medication_name is not None:
            ev.medication_name = medication_name
        if medication_dose is not None:
            ev.medication_dose = medication_dose
        if seizure_duration_sec is not None:
            ev.seizure_duration_sec = seizure_duration_sec

        return ev

    def delete(self, event_id: int) -> bool:
        if event_id in self._events:
            del self._events[event_id]
            return True
        return False


# ---------- tests ----------


@pytest.mark.sociable
def test_create_plain_note_event_stores_all_core_fields():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    ev = repo.create(
        child_id=1,
        type="note",
        occurred_at=ts,
        description="Child felt warm",
    )

    assert ev.id == 1
    assert ev.child_id == 1
    assert ev.type == "note"
    assert ev.description == "Child felt warm"
    assert ev.occurred_at == ts
    # event‑specifieke velden defaulten netjes
    assert ev.temperature is None
    assert ev.medication_name is None
    assert ev.medication_dose is None
    assert ev.seizure_duration_sec is None


@pytest.mark.sociable
def test_create_medication_event_stores_medication_fields():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    ev = repo.create(
        child_id=1,
        type="medication",
        occurred_at=ts,
        description="Paracetamol gegeven",
        temperature=38.2,
        medication_name="Paracetamol",
        medication_dose="125mg",
    )

    assert ev.type == "medication"
    assert ev.temperature == 38.2
    assert ev.medication_name == "Paracetamol"
    assert ev.medication_dose == "125mg"
    # seizure velden blijven leeg
    assert ev.seizure_duration_sec is None


@pytest.mark.sociable
def test_create_seizure_event_stores_seizure_fields():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 14, 0, tzinfo=timezone.utc)

    ev = repo.create(
        child_id=2,
        type="seizure",
        occurred_at=ts,
        description="Koortsstuip",
        temperature=39.1,
        seizure_duration_sec=45,
    )

    assert ev.type == "seizure"
    assert ev.temperature == 39.1
    assert ev.seizure_duration_sec == 45
    # medicatie velden blijven leeg
    assert ev.medication_name is None
    assert ev.medication_dose is None


@pytest.mark.sociable
def test_get_returns_event_when_exists():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = repo.create(child_id=1, type="note", occurred_at=ts)

    fetched = repo.get(created.id)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.child_id == 1


@pytest.mark.sociable
def test_get_returns_none_when_not_found():
    repo = InMemoryEventRepo()

    assert repo.get(9999) is None


@pytest.mark.sociable
def test_list_for_child_orders_by_occurred_at_desc_and_limits():
    repo = InMemoryEventRepo()
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    # child 1: drie events
    for i in range(3):
        repo.create(
            child_id=1,
            type="note",
            occurred_at=base + timedelta(minutes=i),
            description=f"e{i}",
        )
    # child 2: één event (moet eruit gefilterd worden)
    repo.create(
        child_id=2,
        type="note",
        occurred_at=base + timedelta(minutes=10),
        description="other",
    )

    events = repo.list_for_child(child_id=1, limit=2)

    assert len(events) == 2
    assert events[0].occurred_at >= events[1].occurred_at
    assert all(e.child_id == 1 for e in events)


@pytest.mark.sociable
def test_update_event_updates_only_given_fields():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = repo.create(
        child_id=3,
        type="note",
        occurred_at=ts,
        description="Old",
        temperature=38.0,
    )

    new_ts = ts + timedelta(minutes=5)
    updated = repo.update(
        created.id,
        description="New desc",
        temperature=37.5,
        # type niet meegeven om te checken dat hij gelijk blijft
    )

    assert updated is not None
    assert updated.description == "New desc"
    assert updated.temperature == 37.5
    assert updated.type == "note"
    assert updated.occurred_at == ts
    assert updated.child_id == 3


@pytest.mark.sociable
def test_update_event_can_change_medication_and_seizure_fields():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = repo.create(
        child_id=4,
        type="medication",
        occurred_at=ts,
        medication_name="Paracetamol",
        medication_dose="125mg",
    )

    updated = repo.update(
        created.id,
        medication_name="Ibuprofen",
        medication_dose="100mg",
        seizure_duration_sec=30,
    )

    assert updated is not None
    assert updated.medication_name == "Ibuprofen"
    assert updated.medication_dose == "100mg"
    assert updated.seizure_duration_sec == 30


@pytest.mark.sociable
def test_update_event_returns_none_when_not_found():
    repo = InMemoryEventRepo()

    result = repo.update(9999, description="Nope")
    assert result is None


@pytest.mark.sociable
def test_delete_event_deletes_and_returns_true():
    repo = InMemoryEventRepo()
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = repo.create(child_id=5, type="note", occurred_at=ts)

    ok = repo.delete(created.id)

    assert ok is True
    assert repo.get(created.id) is None


@pytest.mark.sociable
def test_delete_event_returns_false_when_not_found():
    repo = InMemoryEventRepo()

    ok = repo.delete(9999)
    assert ok is False
