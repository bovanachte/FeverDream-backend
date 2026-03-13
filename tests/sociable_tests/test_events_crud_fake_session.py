# tests/sociable_tests/test_events_crud_fake_session.py

import pytest
from datetime import datetime, timedelta, timezone
from typing import Any, List

from sqlalchemy import Select
from sqlalchemy.sql.elements import BinaryExpression

from domains.events.models import Event
from domains.events.schemas import EventCreate, EventUpdate
from domains.events import crud as events_crud


class FakeScalarResult:
    def __init__(self, items: List[Event]):
        self._items = items

    def scalars(self):
        return self

    def all(self):
        return list(self._items)

    def scalar_one_or_none(self):
        if not self._items:
            return None
        if len(self._items) == 1:
            return self._items[0]
        raise Exception("More than one row in scalar_one_or_none")


class FakeAsyncSession:
    """
    Smalle fake voor de Event‑CRUD:
    - select(Event).where(Event.id == ...)
    - select(Event).where(Event.child_id == ...).order_by(...).limit(...)
    """

    def __init__(self):
        self.events: dict[int, Event] = {}
        self._next_event_id = 1

    def add(self, obj: Any):
        if isinstance(obj, Event):
            if getattr(obj, "id", None) is None:
                obj.id = self._next_event_id
                self._next_event_id += 1
            self.events[obj.id] = obj

    async def commit(self):
        pass

    async def refresh(self, obj: Any):
        if isinstance(obj, Event) and obj.id in self.events:
            stored = self.events[obj.id]
            for attr in ("child_id", "type", "description", "occurred_at"):
                if hasattr(stored, attr):
                    setattr(obj, attr, getattr(stored, attr))

    async def delete(self, obj: Any):
        if isinstance(obj, Event) and obj.id in self.events:
            del self.events[obj.id]

    async def rollback(self):
        pass

    async def execute(self, statement):
        # Ondersteun alleen Select‑queries
        if not isinstance(statement, Select):
            return FakeScalarResult([])

        items = list(self.events.values())

        # WHERE‑criteria: BinaryExpression(s) zoals Event.id == x
        where_criteria = getattr(statement, "_where_criteria", ()) or ()
        for crit in where_criteria:
            if not isinstance(crit, BinaryExpression):
                continue
            left = crit.left
            right = crit.right
            key = getattr(left, "key", None)
            value = getattr(right, "value", None)

            if key == "id":
                items = [e for e in items if e.id == value]
            elif key == "child_id":
                items = [e for e in items if e.child_id == value]

        # ORDER BY: desc(Event.occurred_at)
        order_clauses = getattr(statement, "_order_by_clauses", ()) or ()
        for ob in order_clauses:
            col = getattr(ob, "element", None) or getattr(ob, "expression", None)
            if getattr(col, "key", None) == "occurred_at":
                items = sorted(
                    items,
                    key=lambda e: e.occurred_at or datetime.min,
                    reverse=True,
                )

        # LIMIT
        limit_val = getattr(statement, "_limit", None)
        if limit_val is not None:
            items = items[:limit_val]

        return FakeScalarResult(items)


# ---------- tests ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_event_creates_and_returns_event():
    db = FakeAsyncSession()
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    event_in = EventCreate(
        child_id=1,
        type="note",
        description="Child felt warm",
        occurred_at=now,
    )

    event = await events_crud.create_event(db, event_in)

    assert event.id == 1
    assert event.child_id == 1
    assert event.type == "note"
    assert event.description == "Child felt warm"
    assert event.occurred_at == now
    assert db.events[1] is event


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_event_returns_event_when_exists():
    db = FakeAsyncSession()
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = await events_crud.create_event(
        db,
        EventCreate(child_id=2, type="note", description=None, occurred_at=now),
    )

    fetched = await events_crud.get_event(db, created.id)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.child_id == 2


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_event_returns_none_when_not_found():
    db = FakeAsyncSession()

    result = await events_crud.get_event(db, event_id=9999)
    assert result is None

# TODO: o((>ω< ))o
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_get_events_for_child_orders_by_occurred_at_desc_and_limits():
#     db = FakeAsyncSession()
#     base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
#
#     for i in range(3):
#         await events_crud.create_event(
#             db,
#             EventCreate(
#                 child_id=1,
#                 type="note",
#                 description=f"e{i}",
#                 occurred_at=base + timedelta(minutes=i),
#             ),
#         )
#
#     await events_crud.create_event(
#         db,
#         EventCreate(
#             child_id=2,
#             type="note",
#             description="other",
#             occurred_at=base + timedelta(minutes=10),
#         ),
#     )
#
#     events = await events_crud.get_events_for_child(db, child_id=1, limit=2)
#
#     assert len(events) == 2
#     assert events[0].occurred_at >= events[1].occurred_at
#     assert all(e.child_id == 1 for e in events)


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_event_updates_only_given_fields():
    db = FakeAsyncSession()
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = await events_crud.create_event(
        db,
        EventCreate(
            child_id=3,
            type="note",
            description="Old",
            occurred_at=now,
        ),
    )

    update_in = EventUpdate(description="New desc")

    updated = await events_crud.update_event(db, created.id, update_in)

    assert updated is not None
    assert updated.description == "New desc"
    assert updated.type == "note"
    assert updated.child_id == 3
    assert updated.occurred_at == now


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_event_returns_none_when_not_found():
    db = FakeAsyncSession()
    update_in = EventUpdate(description="Nope")

    result = await events_crud.update_event(db, event_id=9999, event_in=update_in)
    assert result is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_event_deletes_and_returns_true():
    db = FakeAsyncSession()
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    created = await events_crud.create_event(
        db,
        EventCreate(
            child_id=4,
            type="note",
            description=None,
            occurred_at=now,
        ),
    )

    ok = await events_crud.delete_event(db, created.id)

    assert ok is True
    assert created.id not in db.events


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_event_returns_false_when_not_found():
    db = FakeAsyncSession()

    ok = await events_crud.delete_event(db, event_id=9999)
    assert ok is False
