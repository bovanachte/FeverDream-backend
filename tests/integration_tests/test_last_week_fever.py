# tests/integration_tests/test_last_week_fever.py

import pytest
import pytest_asyncio
from datetime import datetime, timedelta, date, timezone
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy import select

from db.base_class import Base
from db.session import get_db
from domains.children.models import Child
from domains.last_week_fever.models import LastWeekFever
from domains.temperature.models import TemperatureReading
from domains.events.models import Event
from domains.last_week_fever.router import router as last_week_router  # PAS AAN NAAR JOUW ROUTER


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


# ---------- Engine & session ----------

@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="session")
def TestSessionLocal(test_engine):
    return async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture
async def app(TestSessionLocal) -> FastAPI:
    app = FastAPI()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with TestSessionLocal() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
            finally:
                await session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.include_router(last_week_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# ---------- Helpers ----------

@pytest_asyncio.fixture
async def child(TestSessionLocal) -> Child:
    async with TestSessionLocal() as session:
        c = Child(
            name="LW Child",
            date_of_birth=date(2020, 1, 1),
            medical_history=None,
        )
        session.add(c)
        await session.flush()
        c.code = f"CHILD-{c.id}-LW"
        await session.commit()
        await session.refresh(c)
        return c


@pytest_asyncio.fixture
async def last_week_record(TestSessionLocal, child: Child) -> LastWeekFever:
    async with TestSessionLocal() as session:
        r = LastWeekFever(
            child_id=child.id,
            fever_day_count=2,
            max_temp=39.0,
            min_temp=37.0,
            seizure_count=1,
            medication_count=3,
            last_updated=datetime.utcnow().isoformat(),
        )
        session.add(r)
        await session.commit()
        await session.refresh(r)
        return r


# ---------- GET /last-week-fever/child/{child_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_last_week_fever_happy_path(
    client: AsyncClient, last_week_record: LastWeekFever
):
    res = await client.get(f"/last-week-fever/child/{last_week_record.child_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["child_id"] == last_week_record.child_id
    assert data["fever_day_count"] == 2
    assert data["max_temp"] == 39.0
    assert data["seizure_count"] == 1


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_last_week_fever_not_found(client: AsyncClient, child: Child):
    res = await client.get(f"/last-week-fever/child/{child.id}")
    assert res.status_code == 404
    assert "Trigger a refresh first" in res.json()["detail"]


# ---------- POST /last-week-fever/child/{child_id}/refresh ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_refresh_last_week_fever_creates_record(
    client: AsyncClient, TestSessionLocal, child: Child
):
    # Geen bestaande record → refresh moet 'm aanmaken.
    async with TestSessionLocal() as session:
        db_res = await session.execute(
            select(LastWeekFever).where(LastWeekFever.child_id == child.id)
        )
        assert db_res.scalar_one_or_none() is None

    # Mock build_last_week_data zodat we niet alle temperatuur/event logica hoeven te voeden.
    fake_data = {
        "fever_day_count": 3,
        "max_temp": 39.5,
        "min_temp": 36.8,
        "seizure_count": 2,
        "medication_count": 4,
    }

    with patch(
        "domains.last_week_fever.crud.build_last_week_data",
        new=AsyncMock(return_value=fake_data),
    ):
        res = await client.post(f"/last-week-fever/child/{child.id}/refresh")

    assert res.status_code == 200
    data = res.json()
    assert data["child_id"] == child.id
    assert data["fever_day_count"] == 3
    assert data["max_temp"] == 39.5
    assert data["seizure_count"] == 2
    assert data["medication_count"] == 4
    assert data["last_updated"] is not None


@pytest.mark.integration
@pytest.mark.anyio
async def test_refresh_last_week_fever_updates_existing_record(
    client: AsyncClient, last_week_record: LastWeekFever
):
    fake_data = {
        "fever_day_count": 5,
        "max_temp": 40.1,
        "min_temp": 37.2,
        "seizure_count": 0,
        "medication_count": 1,
    }

    with patch(
        "domains.last_week_fever.crud.build_last_week_data",
        new=AsyncMock(return_value=fake_data),
    ):
        res = await client.post(
            f"/last-week-fever/child/{last_week_record.child_id}/refresh"
        )

    assert res.status_code == 200
    data = res.json()
    assert data["id"] == last_week_record.id
    assert data["fever_day_count"] == 5
    assert data["max_temp"] == 40.1
    assert data["min_temp"] == 37.2
    assert data["seizure_count"] == 0
    assert data["medication_count"] == 1
    assert data["last_updated"] is not None


# ---------- build_last_week_data: edge case integratie ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_build_last_week_data_no_readings_no_events(
    TestSessionLocal, child: Child
):
    # Volledige integratie van service-functie, zonder endpoints
    from domains.last_week_fever.service import build_last_week_data

    async with TestSessionLocal() as session:
        data = await build_last_week_data(session, child.id)

    assert data["fever_day_count"] == 0
    assert data["max_temp"] is None
    assert data["min_temp"] is None
    assert data["seizure_count"] == 0
    assert data["medication_count"] == 0


@pytest.mark.integration
@pytest.mark.anyio
async def test_build_last_week_data_with_readings_and_events(
    TestSessionLocal, child: Child
):
    from domains.last_week_fever.service import build_last_week_data

    now = datetime.now(timezone.utc)
    day0 = now - timedelta(days=1)
    day1 = now - timedelta(days=3)
    window_start = now - timedelta(days=6)

    async with TestSessionLocal() as session:
        # Twee dagen met readings, één met koorts
        r1 = TemperatureReading(
            child_id=child.id,
            value=37.2,
            recorded_at=day0,
        )
        r2 = TemperatureReading(
            child_id=child.id,
            value=38.5,
            recorded_at=day1,
        )
        session.add_all([r1, r2])

        # Eén seizure, één medicatie-event in venster
        e1 = Event(
            child_id=child.id,
            type="seizure",
            description="Test seizure",
            occurred_at=day0,
        )
        e2 = Event(
            child_id=child.id,
            type="medication",
            description="Test med",
            occurred_at=day1,
        )
        session.add_all([e1, e2])

        await session.commit()

        data = await build_last_week_data(session, child.id)

    # Koorts op precies 1 dag
    assert data["fever_day_count"] == 1
    assert data["max_temp"] == round(38.5, 2)
    assert data["min_temp"] == round(37.2, 2)
    assert data["seizure_count"] == 1
    assert data["medication_count"] == 1
