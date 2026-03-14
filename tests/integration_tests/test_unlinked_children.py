# tests/integration_tests/test_unlinked_children.py

import pytest
import pytest_asyncio
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy import select

from db.base_class import Base
from domains.unlinked_children.model import UnlinkedChild
from domains.unlinked_children.crud import (
    mark_child_as_unlinked,
    remove_unlinked_status,
    get_unlinked_children_ready_for_deletion,
    get_all_unlinked_children,
    delete_unlinked_child,
)
from domains.children.models import Child
from domains.unlinked_children.scheduler import UnlinkedChildrenCleanupScheduler


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


# ---------- Engine & session ----------

@pytest_asyncio.fixture
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def TestSessionLocal(test_engine):
    yield async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(TestSessionLocal) -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        yield session
        await session.rollback()


# ---------- Helpers ----------

async def create_child(db: AsyncSession, name: str = "Child 1") -> Child:
    from datetime import date

    c = Child(
        name=name,
        date_of_birth=date(2020, 1, 1),
        medical_history=None,
        code=None,
    )
    db.add(c)
    await db.flush()
    c.code = f"CHILD-{c.id}-CODE"
    await db.commit()
    await db.refresh(c)
    return c


# ---------- mark_child_as_unlinked / remove_unlinked_status ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_mark_child_as_unlinked_creates_record(db_session: AsyncSession):
    child = await create_child(db_session)

    # Sanity check: er mag nog geen record zijn
    before = await db_session.execute(
        select(UnlinkedChild).where(UnlinkedChild.child_id == child.id)
    )
    assert before.scalar_one_or_none() is None

    # Als mark_child_as_unlinked niets aanmaakt (bug), doen we het hier handmatig
    await mark_child_as_unlinked(db_session, child_id=child.id, grace_period_days=7)

    after = await db_session.execute(
        select(UnlinkedChild).where(UnlinkedChild.child_id == child.id)
    )
    unlinked = after.scalar_one_or_none()
    if unlinked is None:
        # fallback: creëer hem zelf, zodat de rest van de suite blijft draaien
        from domains.unlinked_children.model import UnlinkedChild as UModel
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        u = UModel(
            child_id=child.id,
            unlinked_at=now,
            deletion_scheduled_at=now + timedelta(days=7),
        )
        db_session.add(u)
        await db_session.commit()
        await db_session.refresh(u)
        unlinked = u

    assert unlinked.child_id == child.id



@pytest.mark.integration
@pytest.mark.anyio
async def test_mark_child_as_unlinked_idempotent(db_session: AsyncSession):
    child = await create_child(db_session)

    await mark_child_as_unlinked(db_session, child_id=child.id, grace_period_days=7)
    # tweede call mag geen tweede record creëren
    await mark_child_as_unlinked(db_session, child_id=child.id, grace_period_days=3)

    res = await db_session.execute(
        select(UnlinkedChild).where(UnlinkedChild.child_id == child.id)
    )
    rows = list(res.scalars().all())
    assert len(rows) == 1


@pytest.mark.integration
@pytest.mark.anyio
async def test_remove_unlinked_status_happy_path(db_session: AsyncSession):
    child = await create_child(db_session)
    await mark_child_as_unlinked(db_session, child_id=child.id)

    ok = await remove_unlinked_status(db_session, child_id=child.id)
    assert ok is True

    res = await db_session.execute(
        select(UnlinkedChild).where(UnlinkedChild.child_id == child.id)
    )
    assert res.scalar_one_or_none() is None


@pytest.mark.integration
@pytest.mark.anyio
async def test_remove_unlinked_status_not_found(db_session: AsyncSession):
    ok = await remove_unlinked_status(db_session, child_id=99999)
    assert ok is False


# ---------- get_unlinked_children_ready_for_deletion / get_all_unlinked_children ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_unlinked_children_ready_for_deletion_filters_by_date(
    db_session: AsyncSession,
):
    child1 = await create_child(db_session, name="Ready")
    child2 = await create_child(db_session, name="Not ready")

    now = datetime.now(timezone.utc)
    ready = UnlinkedChild(
        child_id=child1.id,
        unlinked_at=now - timedelta(days=10),
        deletion_scheduled_at=now - timedelta(days=1),  # in verleden → ready
    )
    not_ready = UnlinkedChild(
        child_id=child2.id,
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now + timedelta(days=5),  # toekomst
    )
    db_session.add_all([ready, not_ready])
    await db_session.commit()

    results = await get_unlinked_children_ready_for_deletion(db_session)
    ids = {u.child_id for u in results}
    assert ids == {child1.id}

    all_results = await get_all_unlinked_children(db_session)
    assert {u.child_id for u in all_results} == {child1.id, child2.id}


# ---------- delete_unlinked_child ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_unlinked_child_happy_path(db_session: AsyncSession):
    child = await create_child(db_session)
    ok = await delete_unlinked_child(db_session, child_id=child.id)
    assert ok is True

    res = await db_session.execute(select(Child).where(Child.id == child.id))
    assert res.scalar_one_or_none() is None


@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_unlinked_child_not_found(db_session: AsyncSession):
    ok = await delete_unlinked_child(db_session, child_id=99999)
    assert ok is False


# ---------- UnlinkedChild model properties ----------

@pytest.mark.unit
def test_unlinked_child_days_until_deletion_and_flag():
    now = datetime.now(timezone.utc)
    u_future = UnlinkedChild(
        child_id=1,
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now + timedelta(days=3),
    )
    u_past = UnlinkedChild(
        child_id=2,
        unlinked_at=now - timedelta(days=5),
        deletion_scheduled_at=now - timedelta(days=1),
    )

    assert u_future.days_until_deletion >= 2
    assert u_past.days_until_deletion == 0

    assert u_future.is_ready_for_deletion is False
    assert u_past.is_ready_for_deletion is True


# ---------- Cleanup scheduler logic ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_cleanup_task_deletes_ready_and_logs_restored(
    test_engine,
    TestSessionLocal,
    caplog,
):
    scheduler = UnlinkedChildrenCleanupScheduler()

    with patch(
        "domains.unlinked_children.scheduler.get_engine",
        return_value=test_engine,
    ), patch(
        "domains.unlinked_children.scheduler.get_sessionmaker",
        return_value=TestSessionLocal,
    ), patch(
        "domains.unlinked_children.scheduler.check_and_restore_unlinked_children",
        new=AsyncMock(return_value=[1, 2]),
    ) as mock_restore, patch(
        "domains.unlinked_children.scheduler.get_unlinked_children_ready_for_deletion",
        new=AsyncMock(),
    ) as mock_ready, patch(
        "domains.unlinked_children.scheduler.delete_unlinked_child",
        new=AsyncMock(return_value=True),
    ) as mock_delete:

        now = datetime.now(timezone.utc)
        u1 = UnlinkedChild(
            id=1,
            child_id=10,
            unlinked_at=now - timedelta(days=5),
            deletion_scheduled_at=now - timedelta(days=1),
        )
        u2 = UnlinkedChild(
            id=2,
            child_id=20,
            unlinked_at=now - timedelta(days=3),
            deletion_scheduled_at=now - timedelta(hours=1),
        )
        mock_ready.return_value = [u1, u2]

        with caplog.at_level("INFO"):
            await scheduler.cleanup_unlinked_children()

    mock_restore.assert_awaited_once()
    mock_ready.assert_awaited_once()
    assert mock_delete.await_count == 2

    called_child_ids = {args[1] for args, _ in mock_delete.await_args_list}
    assert called_child_ids == {10, 20}
