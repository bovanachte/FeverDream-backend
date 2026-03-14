# tests/integration_tests/test_fever_profile_scheduler.py

import pytest
import pytest_asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from db.base_class import Base
from services.fever_profile_scheduler import (  # pad aanpassen indien nodig
    FeverProfileScheduler,
    get_scheduler,
    start_scheduler,
    stop_scheduler,
    switch_scheduler_mode,
    trigger_manual_analysis,
)
from domains.children.models import Child


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


# ---------- Engine & session voor tests die een echte AsyncSession nodig hebben ----------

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


# ---------- _get_active_children ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_active_children_happy_path():
    scheduler = FeverProfileScheduler()

    # Fake result voor eerste execute (TemperatureReading.child_id query)
    class FakeResultChildIds:
        def fetchall(self):
            return [(1,), (2,)]

    # Fake result voor tweede execute (Child query)
    class FakeResultChildren:
        class _Scalars:
            def all(self):
                c1 = Child(id=1, name="Alice")
                c2 = Child(id=2, name="Bob")
                return [c1, c2]

        def scalars(self):
            return self._Scalars()

    db = MagicMock()
    db.execute = AsyncMock(side_effect=[FakeResultChildIds(), FakeResultChildren()])

    result = await scheduler._get_active_children(db)
    assert len(result) == 2
    assert {c.id for c in result} == {1, 2}


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_active_children_no_data_returns_empty():
    scheduler = FeverProfileScheduler()

    class FakeResultEmpty:
        def fetchall(self):
            return []

    db = MagicMock()
    db.execute = AsyncMock(return_value=FakeResultEmpty())

    result = await scheduler._get_active_children(db)
    assert result == []


# ---------- analyze_all_active_children ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_analyze_all_active_children_happy_path(test_engine, TestSessionLocal, caplog, monkeypatch):
    scheduler = FeverProfileScheduler(mode="weekly")

    # Patch engine + sessionmaker zodat de code jouw test_engine en TestSessionLocal gebruikt
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_engine",
        lambda: test_engine,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        lambda engine: TestSessionLocal,
    )

    # Mock _get_active_children zodat we geen echte DB‑queries doen
    child1 = Child(id=1, name="Alice")
    child2 = Child(id=2, name="Bob")
    scheduler._get_active_children = AsyncMock(return_value=[child1, child2])  # type: ignore

    # Mock update_fever_profile_analysis
    class FakeProfile:
        def __init__(self, episodes):
            self.total_fever_episodes = episodes

    with patch(
        "services.fever_profile_scheduler.update_fever_profile_analysis",
        new=AsyncMock(side_effect=[FakeProfile(3), FakeProfile(1)]),
    ) as mock_update:
        with caplog.at_level("INFO"):
            await scheduler.analyze_all_active_children()

    assert mock_update.await_count == 2
    called_child_ids = {kwargs["child_id"] for _, kwargs in mock_update.await_args_list}
    assert called_child_ids == {1, 2}


@pytest.mark.integration
@pytest.mark.anyio
async def test_analyze_all_active_children_handles_child_error(
    test_engine, TestSessionLocal, caplog, monkeypatch
):
    scheduler = FeverProfileScheduler(mode="daily")

    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_engine",
        lambda: test_engine,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        lambda engine: TestSessionLocal,
    )

    child1 = Child(id=1, name="Good")
    child2 = Child(id=2, name="Bad")
    scheduler._get_active_children = AsyncMock(return_value=[child1, child2])  # type: ignore

    async def fake_update(db, child_id, analysis_period_days, min_fever_threshold):
        if child_id == 2:
            raise RuntimeError("boom")
        class P:
            total_fever_episodes = 2
        return P()

    with patch(
        "services.fever_profile_scheduler.update_fever_profile_analysis",
        new=AsyncMock(side_effect=fake_update),
    ) as mock_update, caplog.at_level("ERROR"):
        await scheduler.analyze_all_active_children()

    assert mock_update.await_count == 2
    assert any("Error analyzing child 2" in rec.message for rec in caplog.records)


# ---------- refresh_all_last_week_fever ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_refresh_all_last_week_fever_happy_path(
    test_engine, TestSessionLocal, monkeypatch
):
    scheduler = FeverProfileScheduler()

    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_engine",
        lambda: test_engine,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        lambda engine: TestSessionLocal,
    )

    child1 = Child(id=1, name="Alice")
    child2 = Child(id=2, name="Bob")
    scheduler._get_active_children = AsyncMock(return_value=[child1, child2])  # type: ignore

    with patch(
        "services.fever_profile_scheduler.refresh_last_week_fever",
        new=AsyncMock(return_value=None),
    ) as mock_refresh:
        await scheduler.refresh_all_last_week_fever()

    assert mock_refresh.await_count == 2
    called_ids = {args[1] for args, _ in mock_refresh.await_args_list}
    assert called_ids == {1, 2}


@pytest.mark.integration
@pytest.mark.anyio
async def test_refresh_all_last_week_fever_child_error_logged(
    test_engine, TestSessionLocal, caplog, monkeypatch
):
    scheduler = FeverProfileScheduler()

    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_engine",
        lambda: test_engine,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        lambda engine: TestSessionLocal,
    )

    child1 = Child(id=1, name="Good")
    child2 = Child(id=2, name="Bad")
    scheduler._get_active_children = AsyncMock(return_value=[child1, child2])  # type: ignore

    async def fake_refresh(db, child_id):
        if child_id == 2:
            raise RuntimeError("refresh error")

    with patch(
        "services.fever_profile_scheduler.refresh_last_week_fever",
        new=AsyncMock(side_effect=fake_refresh),
    ), caplog.at_level("ERROR"):
        await scheduler.refresh_all_last_week_fever()

    assert any("Error refreshing last-week fever for child 2" in r.message for r in caplog.records)

