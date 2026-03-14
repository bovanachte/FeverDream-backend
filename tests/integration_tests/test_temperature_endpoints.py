# tests/integration_tests/test_temperature_endpoints.py

import pytest
import pytest_asyncio
from datetime import datetime, timedelta, timezone, date
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from db.base_class import Base
from db.session import get_db
from domains.temperature.models import TemperatureReading
from domains.temperature.router import router as temperature_router
from domains.children.models import Child
from domains.sensors.models import Sensor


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
    app.include_router(temperature_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# ---------- Helpers ----------

async def create_child(session_factory, name: str = "Child 1") -> Child:
    async with session_factory() as session:
        c = Child(
            name=name,
            date_of_birth=date(2020, 1, 1),
            medical_history=None,
            code=None,
        )
        session.add(c)
        await session.flush()
        c.code = f"CHILD-{c.id}-CODE"
        await session.commit()
        await session.refresh(c)
        return c


async def create_sensor(session_factory, child: Child | None = None) -> Sensor:
    async with session_factory() as session:
        s = Sensor(
            name="Sensor A",
            hardware_id=f"HW-{datetime.now().timestamp()}",
            placement="Torso",
            is_active=True,
            child_id=child.id if child else None,
        )
        session.add(s)
        await session.commit()
        await session.refresh(s)
        return s


async def create_reading_db(
    session_factory,
    child_id: int,
    sensor_id: int | None,
    value: float,
    recorded_at: datetime,
    range_status: str | None = None,
    status: str | None = None,
) -> TemperatureReading:
    async with session_factory() as session:
        r = TemperatureReading(
            child_id=child_id,
            sensor_id=sensor_id,
            value=value,
            recorded_at=recorded_at,
            range_status=range_status,
            status=status,
        )
        session.add(r)
        await session.commit()
        await session.refresh(r)
        return r


# ---------- POST /temperature/ ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_create_temperature_happy_path_no_alert(
    client: AsyncClient,
    TestSessionLocal,
):
    child = await create_child(TestSessionLocal)
    sensor = await create_sensor(TestSessionLocal, child)

    # Mock: geen alert, maar wel statuses teruggeven
    with patch(
        "domains.temperature.router.process_new_reading",
        new=AsyncMock(return_value=(False, "normal", "stable")),
    ) as mock_process, patch(
        "domains.temperature.router.trigger_fever_alert",
        new=AsyncMock(),
    ) as mock_alert:
        payload = {
            "child_id": child.id,
            "sensor_id": sensor.id,
            "value": 37.2,
            "range_status": None,
            "status": None,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        res = await client.post("/temperature/", json=payload)

    assert res.status_code == 200
    data = res.json()
    # process_new_reading werd aangeroepen met juiste waardes
    mock_process.assert_awaited_once()
    mock_alert.assert_not_awaited()

    assert data["child_id"] == child.id
    assert data["sensor_id"] == sensor.id
    assert data["value"] == 37.2
    # range_status/status komen uit process_new_reading override
    assert data["range_status"] == "normal"
    assert data["status"] == "stable"
    assert "id" in data
    assert "date_created" in data
    assert "date_modified" in data


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_temperature_triggers_alert(
    client: AsyncClient,
    TestSessionLocal,
):
    child = await create_child(TestSessionLocal)
    sensor = await create_sensor(TestSessionLocal, child)

    with patch(
        "domains.temperature.router.process_new_reading",
        new=AsyncMock(return_value=(True, "high fever", "rapidly rising")),
    ) as mock_process, patch(
        "domains.temperature.router.trigger_fever_alert",
        new=AsyncMock(),
    ) as mock_alert:
        payload = {
            "child_id": child.id,
            "sensor_id": sensor.id,
            "value": 40.1,
            "range_status": None,
            "status": None,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        res = await client.post("/temperature/", json=payload)

    assert res.status_code == 200
    mock_process.assert_awaited_once()
    mock_alert.assert_awaited_once()

    data = res.json()
    assert data["range_status"] == "high fever"
    assert data["status"] == "rapidly rising"


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_temperature_validation_error_missing_value(client: AsyncClient):
    payload = {
        "child_id": 1,
        "sensor_id": 1,
        # "value" ontbreekt
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await client.post("/temperature/", json=payload)
    assert res.status_code == 422


# ---------- GET /temperature/child/{child_id} (all / limited) ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_list_readings_for_child_happy_path_recent_first(
    client: AsyncClient,
    TestSessionLocal,
):
    child = await create_child(TestSessionLocal)
    sensor = await create_sensor(TestSessionLocal, child)
    now = datetime.now(timezone.utc)

    r1 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=37.0,
        recorded_at=now - timedelta(minutes=30),
    )
    r2 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=38.0,
        recorded_at=now - timedelta(minutes=10),
    )
    r3 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=39.0,
        recorded_at=now - timedelta(minutes=5),
    )

    res = await client.get(f"/temperature/child/{child.id}?limit=2")
    assert res.status_code == 200
    data = res.json()
    # /child/{id} zonder range_hours gebruikt get_readings_for_child,
    # die sorteert DESC, dus nieuwste eerst.
    assert len(data) == 2
    returned_ids = [d["id"] for d in data]
    assert returned_ids == [r3.id, r2.id]


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_readings_for_child_no_readings(
    client: AsyncClient,
    TestSessionLocal,
):
    child = await create_child(TestSessionLocal)

    res = await client.get(f"/temperature/child/{child.id}")
    assert res.status_code == 200
    assert res.json() == []


# ---------- GET /temperature/child/{child_id}?range_hours=... ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_list_readings_for_child_range_happy_path(
    client: AsyncClient,
    TestSessionLocal,
):
    child = await create_child(TestSessionLocal)
    sensor = await create_sensor(TestSessionLocal, child)
    now = datetime.now(timezone.utc)

    # 5 uur geleden: buiten 2‑uur venster
    await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=36.5,
        recorded_at=now - timedelta(hours=5),
    )
    # 90 en 30 minuten geleden: binnen 2‑uur venster
    r_in1 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=37.5,
        recorded_at=now - timedelta(minutes=90),
    )
    r_in2 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=38.0,
        recorded_at=now - timedelta(minutes=30),
    )

    res = await client.get(f"/temperature/child/{child.id}?range_hours=2")
    assert res.status_code == 200
    data = res.json()
    ids = [d["id"] for d in data]
    # get_readings_for_child_range sorteert ASC op recorded_at
    assert ids == [r_in1.id, r_in2.id]


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_readings_for_child_range_no_matches(
    client: AsyncClient,
    TestSessionLocal,
):
    child = await create_child(TestSessionLocal)
    sensor = await create_sensor(TestSessionLocal, child)
    now = datetime.now(timezone.utc)

    await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=36.5,
        recorded_at=now - timedelta(hours=10),
    )

    res = await client.get(f"/temperature/child/{child.id}?range_hours=1")
    assert res.status_code == 200
    assert res.json() == []


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_readings_for_child_range_ignores_limit(
    client: AsyncClient,
    TestSessionLocal,
):
    """range_hours heeft voorrang; limit wordt alleen gebruikt zonder range_hours."""
    child = await create_child(TestSessionLocal)
    sensor = await create_sensor(TestSessionLocal, child)
    now = datetime.now(timezone.utc)

    r1 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=37.0,
        recorded_at=now - timedelta(minutes=50),
    )
    r2 = await create_reading_db(
        TestSessionLocal,
        child_id=child.id,
        sensor_id=sensor.id,
        value=37.5,
        recorded_at=now - timedelta(minutes=40),
    )

    res = await client.get(
        f"/temperature/child/{child.id}?range_hours=2&limit=1"
    )
    assert res.status_code == 200
    data = res.json()
    ids = [d["id"] for d in data]
    assert ids == [r1.id, r2.id]
