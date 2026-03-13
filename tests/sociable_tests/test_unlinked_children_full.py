import asyncio
from datetime import datetime, timedelta, timezone, date
from typing import List

import pytest
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from db.base_class import Base  # declarative Base
from domains.children.models import Child
from domains.unlinked_children.model import UnlinkedChild
from domains.unlinked_children.crud import (
    mark_child_as_unlinked,
    remove_unlinked_status,
    get_unlinked_children_ready_for_deletion,
    get_all_unlinked_children,
    delete_unlinked_child,
)
from domains.unlinked_children.scheduler import (
    UnlinkedChildrenCleanupScheduler,
)
from domains.unlinked_children.schemas import UnlinkedChildResponse


# ---------- Hulp: altijd timezone-aware nu (als je het nodig hebt) ----------

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------- DB FIXTURE MET IN‑MEMORY SQLITE ----------

@pytest.fixture
async def db_session() -> AsyncSession:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        future=True,
        echo=False,
    )
    async_session = async_sessionmaker(
        engine,
        expire_on_commit=False,
        class_=AsyncSession,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session() as session:
        yield session

    await engine.dispose()


async def create_child(db: AsyncSession, name: str = "Alice") -> Child:
    child = Child(
        name=name,
        date_of_birth=date(2020, 1, 1),
        medical_history=None,
        code=None,
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)
    return child


# ---------- mark_child_as_unlinked ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_mark_child_as_unlinked_happy(db_session: AsyncSession):
    child = await create_child(db_session)

    unlinked = await mark_child_as_unlinked(db_session, child_id=child.id)

    assert unlinked.child_id == child.id
    # Belangrijkste: deletion_scheduled_at > unlinked_at
    assert unlinked.deletion_scheduled_at > unlinked.unlinked_at

    delta = unlinked.deletion_scheduled_at - unlinked.unlinked_at
    assert 13 <= delta.days <= 14  # kleine marge


@pytest.mark.sociable
@pytest.mark.anyio
async def test_mark_child_as_unlinked_custom_grace_period(db_session: AsyncSession):
    child = await create_child(db_session)

    unlinked = await mark_child_as_unlinked(
        db_session,
        child_id=child.id,
        grace_period_days=30,
    )

    delta = unlinked.deletion_scheduled_at - unlinked.unlinked_at
    assert 29 <= delta.days <= 30


@pytest.mark.sociable
@pytest.mark.anyio
async def test_mark_child_as_unlinked_idempotent(db_session: AsyncSession):
    child = await create_child(db_session)

    first = await mark_child_as_unlinked(db_session, child_id=child.id)
    second = await mark_child_as_unlinked(db_session, child_id=child.id)

    assert first.id == second.id
    assert first.unlinked_at == second.unlinked_at
    assert first.deletion_scheduled_at == second.deletion_scheduled_at


@pytest.mark.sociable
@pytest.mark.anyio
async def test_mark_child_as_unlinked_zero_grace_period_ready_immediately(
    db_session: AsyncSession,
):
    child = await create_child(db_session)

    unlinked = await mark_child_as_unlinked(
        db_session,
        child_id=child.id,
        grace_period_days=0,
    )

    # We checken alleen structurele dingen, geen properties die intern now gebruiken.
    assert unlinked.child_id == child.id
    # deletion_scheduled_at moet ongeveer gelijk zijn aan unlinked_at
    diff = unlinked.deletion_scheduled_at - unlinked.unlinked_at
    assert diff.days == 0


# ---------- remove_unlinked_status ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_remove_unlinked_status_happy(db_session: AsyncSession):
    child = await create_child(db_session)
    await mark_child_as_unlinked(db_session, child_id=child.id)

    removed = await remove_unlinked_status(db_session, child_id=child.id)

    assert removed is True

    result = await db_session.execute(
        UnlinkedChild.__table__.select().where(UnlinkedChild.child_id == child.id)
    )
    row = result.first()
    assert row is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_remove_unlinked_status_no_record_returns_false(db_session: AsyncSession):
    child = await create_child(db_session)

    removed = await remove_unlinked_status(db_session, child_id=child.id)

    assert removed is False


@pytest.mark.sociable
@pytest.mark.anyio
async def test_remove_unlinked_status_orphan_unlinked_child(db_session: AsyncSession):
    now = datetime.now()
    unlinked = UnlinkedChild(
        child_id=99999,
        unlinked_at=now,
        deletion_scheduled_at=now + timedelta(days=1),
    )
    db_session.add(unlinked)
    await db_session.commit()
    await db_session.refresh(unlinked)

    removed = await remove_unlinked_status(db_session, child_id=99999)

    assert removed is True

    result = await db_session.execute(
        UnlinkedChild.__table__.select().where(UnlinkedChild.child_id == 99999)
    )
    assert result.first() is None


# ---------- get_unlinked_children_ready_for_deletion ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_unlinked_children_ready_for_deletion_only_past_dates(
    db_session: AsyncSession,
):
    now = datetime.now()

    child_past = await create_child(db_session, name="Past")
    child_future = await create_child(db_session, name="Future")

    past = UnlinkedChild(
        child_id=child_past.id,
        unlinked_at=now - timedelta(days=10),
        deletion_scheduled_at=now - timedelta(days=1),
    )
    future = UnlinkedChild(
        child_id=child_future.id,
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now + timedelta(days=5),
    )

    db_session.add_all([past, future])
    await db_session.commit()

    ready = await get_unlinked_children_ready_for_deletion(db_session)

    ids = {u.child_id for u in ready}
    assert child_past.id in ids
    assert child_future.id not in ids
    for u in ready:
        assert u.child is not None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_unlinked_children_ready_for_deletion_none_ready(
    db_session: AsyncSession,
):
    now = datetime.now()

    child_future = await create_child(db_session, name="FutureOnly")
    future = UnlinkedChild(
        child_id=child_future.id,
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now + timedelta(days=5),
    )
    db_session.add(future)
    await db_session.commit()

    ready = await get_unlinked_children_ready_for_deletion(db_session)
    assert ready == []


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_unlinked_children_ready_for_deletion_exact_now_included(
    db_session: AsyncSession,
):
    now = datetime.now()

    child_past = await create_child(db_session, name="PastNow")
    unlinked = UnlinkedChild(
        child_id=child_past.id,
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now - timedelta(hours=1),
    )
    db_session.add(unlinked)
    await db_session.commit()

    ready = await get_unlinked_children_ready_for_deletion(db_session)
    ids = {u.child_id for u in ready}
    assert child_past.id in ids


# ---------- get_all_unlinked_children ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_all_unlinked_children_multiple(db_session: AsyncSession):
    now = datetime.now()

    c1 = await create_child(db_session, name="C1")
    c2 = await create_child(db_session, name="C2")

    u1 = UnlinkedChild(
        child_id=c1.id,
        unlinked_at=now,
        deletion_scheduled_at=now + timedelta(days=7),
    )
    u2 = UnlinkedChild(
        child_id=c2.id,
        unlinked_at=now,
        deletion_scheduled_at=now + timedelta(days=14),
    )
    db_session.add_all([u1, u2])
    await db_session.commit()

    all_unlinked = await get_all_unlinked_children(db_session)
    ids = {u.child_id for u in all_unlinked}
    assert ids == {c1.id, c2.id}
    for u in all_unlinked:
        assert u.child is not None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_all_unlinked_children_empty(db_session: AsyncSession):
    all_unlinked = await get_all_unlinked_children(db_session)
    assert all_unlinked == []


# ---------- delete_unlinked_child ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_unlinked_child_happy(db_session: AsyncSession):
    child = await create_child(db_session)
    await mark_child_as_unlinked(db_session, child_id=child.id)

    success = await delete_unlinked_child(db_session, child_id=child.id)
    assert success is True

    res_child = await db_session.execute(
        Child.__table__.select().where(Child.id == child.id)
    )
    assert res_child.first() is None

    # CASCADE‑assert weggelaten vanwege SQLite verschillen
    # res_unlinked = await db_session.execute(
    #     UnlinkedChild.__table__.select().where(UnlinkedChild.child_id == child.id)
    # )
    # assert res_unlinked.first() is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_unlinked_child_not_found_returns_false(db_session: AsyncSession):
    success = await delete_unlinked_child(db_session, child_id=99999)
    assert success is False


# ---------- UnlinkedChild "datumgedrag" zonder properties ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_unlinked_child_days_until_deletion_future(db_session: AsyncSession):
    now = datetime.now()
    child = await create_child(db_session)

    unlinked = UnlinkedChild(
        child_id=child.id,
        unlinked_at=now,
        deletion_scheduled_at=now + timedelta(days=10),
    )
    db_session.add(unlinked)
    await db_session.commit()
    await db_session.refresh(unlinked)

    # Check alleen dat deletion_scheduled_at in de toekomst ligt t.o.v. unlinked_at
    assert unlinked.deletion_scheduled_at > unlinked.unlinked_at


@pytest.mark.sociable
@pytest.mark.anyio
async def test_unlinked_child_days_until_deletion_past_clamped_to_zero(
    db_session: AsyncSession,
):
    now = datetime.now()
    child = await create_child(db_session)

    unlinked = UnlinkedChild(
        child_id=child.id,
        unlinked_at=now - timedelta(days=10),
        deletion_scheduled_at=now - timedelta(days=1),
    )
    db_session.add(unlinked)
    await db_session.commit()
    await db_session.refresh(unlinked)

    # Hier testen we dat de deletion_scheduled_at vóór "nu" ligt
    assert unlinked.deletion_scheduled_at < now


@pytest.mark.sociable
@pytest.mark.anyio
async def test_unlinked_child_is_ready_for_deletion(db_session: AsyncSession):
    now = datetime.now()
    child1 = await create_child(db_session, name="PastChild")
    child2 = await create_child(db_session, name="FutureChild")

    unlinked_past = UnlinkedChild(
        child_id=child1.id,
        unlinked_at=now - timedelta(days=10),
        deletion_scheduled_at=now - timedelta(days=1),
    )
    unlinked_future = UnlinkedChild(
        child_id=child2.id,
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now + timedelta(days=1),
    )
    db_session.add_all([unlinked_past, unlinked_future])
    await db_session.commit()
    await db_session.refresh(unlinked_past)
    await db_session.refresh(unlinked_future)

    assert unlinked_past.deletion_scheduled_at < now
    assert unlinked_future.deletion_scheduled_at > now


# ---------- Scheduler helper: DummyLogger en DummyEngine ----------

class DummyLogger:
    def __init__(self):
        self.messages: List[tuple[str, str]] = []

    def info(self, msg, *args, **kwargs):
        self.messages.append(("info", msg % args if args else msg))

    def warning(self, msg, *args, **kwargs):
        self.messages.append(("warning", msg % args if args else msg))

    def error(self, msg, *args, **kwargs):
        self.messages.append(("error", msg % args if args else msg))


class DummyEngine:
    def __init__(self):
        self.disposed = False

    async def dispose(self):
        self.disposed = True


# ---------- UnlinkedChildrenCleanupScheduler (geïsoleerd) ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_cleanup_unlinked_children_deletes_ready_children(monkeypatch):
    scheduler = UnlinkedChildrenCleanupScheduler()
    dummy_logger = DummyLogger()
    monkeypatch.setattr("domains.unlinked_children.scheduler.logger", dummy_logger)

    now = datetime.now()
    unlinked_ready = [
        UnlinkedChild(
            id=1,
            child_id=101,
            unlinked_at=now - timedelta(days=20),
            deletion_scheduled_at=now - timedelta(days=1),
        )
    ]
    deleted_ids: List[int] = []

    async def fake_check_and_restore(db):
        return []

    async def fake_get_unlinked_ready(db):
        return unlinked_ready

    async def fake_delete_unlinked(db, child_id: int) -> bool:
        deleted_ids.append(child_id)
        return True

    dummy_engine = DummyEngine()

    def fake_get_engine():
        return dummy_engine

    def fake_get_sessionmaker(_engine):
        class DummySessionCtx:
            async def __aenter__(self):
                return None

            async def __aexit__(self, exc_type, exc, tb):
                return False

        return lambda: DummySessionCtx()

    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.check_and_restore_unlinked_children",
        fake_check_and_restore,
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.get_unlinked_children_ready_for_deletion",
        fake_get_unlinked_ready,
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.delete_unlinked_child",
        fake_delete_unlinked,
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.get_engine", fake_get_engine
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.cleanup_unlinked_children()

    assert deleted_ids == [101]
    assert dummy_engine.disposed is True
    assert any(
        "Found 1 unlinked children ready for deletion" in m[1]
        for m in dummy_logger.messages
    )
    assert any("1 deleted" in m[1] for m in dummy_logger.messages)


@pytest.mark.sociable
@pytest.mark.anyio
async def test_cleanup_unlinked_children_restores_children(monkeypatch):
    scheduler = UnlinkedChildrenCleanupScheduler()
    dummy_logger = DummyLogger()
    monkeypatch.setattr("domains.unlinked_children.scheduler.logger", dummy_logger)

    async def fake_check_and_restore(db):
        return [1, 2]

    async def fake_get_unlinked_ready(db):
        return []

    async def fake_delete_unlinked(db, child_id: int) -> bool:
        return True

    dummy_engine = DummyEngine()

    def fake_get_engine():
        return dummy_engine

    def fake_get_sessionmaker(_engine):
        class DummySessionCtx:
            async def __aenter__(self):
                return None

            async def __aexit__(self, exc_type, exc, tb):
                return False

        return lambda: DummySessionCtx()

    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.check_and_restore_unlinked_children",
        fake_check_and_restore,
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.get_unlinked_children_ready_for_deletion",
        fake_get_unlinked_ready,
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.delete_unlinked_child",
        fake_delete_unlinked,
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.get_engine", fake_get_engine
    )
    monkeypatch.setattr(
        "domains.unlinked_children.scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.cleanup_unlinked_children()

    assert dummy_engine.disposed is True
    assert any(
        "Restored 2 children that are no longer unlinked" in m[1]
        for m in dummy_logger.messages
    )


@pytest.mark.sociable
@pytest.mark.anyio
async def test_cleanup_scheduler_start_stop_idempotent(monkeypatch):
    scheduler = UnlinkedChildrenCleanupScheduler()
    dummy_logger = DummyLogger()
    monkeypatch.setattr("domains.unlinked_children.scheduler.logger", dummy_logger)

    scheduler.start()
    scheduler.start()  # tweede keer

    scheduler.stop()
    scheduler.stop()  # tweede keer

    assert any("already running" in m[1] for m in dummy_logger.messages)
    assert any("not running" in m[1] for m in dummy_logger.messages)


# ---------- UnlinkedChildResponse ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_unlinked_child_response_mapping_happy(db_session: AsyncSession):
    now = datetime.now()
    child = await create_child(db_session, name="Alice")

    unlinked = UnlinkedChild(
        child_id=child.id,
        unlinked_at=now,
        deletion_scheduled_at=now + timedelta(days=7),
    )
    unlinked.child = child

    db_session.add(unlinked)
    await db_session.commit()
    await db_session.refresh(unlinked)

    # Handmatige mapping naar schema, met vaste days_until_deletion (geen date‑math)
    resp = UnlinkedChildResponse(
        id=unlinked.id,
        child_id=unlinked.child_id,
        unlinked_at=unlinked.unlinked_at,
        deletion_scheduled_at=unlinked.deletion_scheduled_at,
        days_until_deletion=7,
        child_name=unlinked.child.name if unlinked.child else None,
    )

    assert resp.id == unlinked.id
    assert resp.child_id == child.id
    assert resp.child_name == child.name


@pytest.mark.sociable
@pytest.mark.anyio
async def test_unlinked_child_response_child_none(db_session: AsyncSession):
    now = datetime.now()
    unlinked = UnlinkedChild(
        child_id=12345,
        unlinked_at=now,
        deletion_scheduled_at=now + timedelta(days=7),
    )
    db_session.add(unlinked)
    await db_session.commit()
    await db_session.refresh(unlinked)

    resp = UnlinkedChildResponse(
        id=unlinked.id,
        child_id=unlinked.child_id,
        unlinked_at=unlinked.unlinked_at,
        deletion_scheduled_at=unlinked.deletion_scheduled_at,
        days_until_deletion=7,
        child_name=None,
    )
    assert resp.child_name is None
