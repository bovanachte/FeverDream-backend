# tests/sociable_tests/test_temperature_full.py

import pytest
from typing import AsyncGenerator, Optional
from datetime import datetime, timedelta, timezone, date as date_cls

from fastapi import FastAPI, status
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)
from sqlalchemy import select

from db.base_class import Base
from db.session import get_db

from domains.temperature.models import TemperatureReading
from domains.temperature.router import router as temp_router
import domains.temperature.crud as temp_crud
from domains.temperature.schemas import TemperatureCreate
from domains.temperature.service import (
    classify_range,
    classify_trend,
    process_new_reading,
    ReadingLike,
)
from domains.children.models import Child


# ---------- async test-DB + app setup ----------

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine_test = create_async_engine(
    TEST_DATABASE_URL,
    future=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine_test,
    class_=AsyncSession,
    expire_on_commit=False,
)


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session", autouse=True)
async def setup_db():
    async with engine_test.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


@pytest.fixture
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
        await session.rollback()


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        finally:
            await session.close()


async def create_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(temp_router)
    app.dependency_overrides[get_db] = override_get_db
    return app


@pytest.fixture
async def client() -> AsyncClient:
    app = await create_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac


# ---------- helpers ----------

_child_counter = 0


async def create_child(
    db: AsyncSession,
    name: str = "Child",
) -> Child:
    global _child_counter
    _child_counter += 1
    child = Child(
        name=f"{name}-{_child_counter}",
        code=f"TEMP-CHILD-{_child_counter}",
        date_of_birth=date_cls(2020, 1, 1),
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)
    return child


# ---------- CRUD: create_temperature_reading / get_readings_for_child / get_readings_for_child_range ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_temperature_reading_sets_range_and_status(db: AsyncSession):
    child = await create_child(db)
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    reading_in = TemperatureCreate(
        child_id=child.id,
        sensor_id=None,
        value=38.2,
        range_status=None,
        status=None,
        recorded_at=now,
    )

    created = await temp_crud.create_temperature_reading(
        db,
        reading_in,
        range_status="fever",
        status="rising slowly",
    )

    assert created.id is not None
    assert created.child_id == child.id
    assert created.value == 38.2
    assert created.range_status == "fever"
    assert created.status == "rising slowly"
    # tolerant op tz‑naive vs tz‑aware
    assert created.recorded_at.hour == now.hour
    assert created.recorded_at.minute == now.minute


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_temperature_reading_leaves_existing_range_status(db: AsyncSession):
    child = await create_child(db)
    now = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    reading_in = TemperatureCreate(
        child_id=child.id,
        sensor_id=None,
        value=37.0,
        range_status="normal",
        status="stable",
        recorded_at=now,
    )

    created = await temp_crud.create_temperature_reading(db, reading_in)

    assert created.range_status == "normal"
    assert created.status == "stable"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_readings_for_child_returns_limited_and_sorted(db: AsyncSession):
    child = await create_child(db)
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    for i in range(5):
        await temp_crud.create_temperature_reading(
            db,
            TemperatureCreate(
                child_id=child.id,
                sensor_id=None,
                value=37.0 + i * 0.1,
                range_status=None,
                status=None,
                recorded_at=now + timedelta(minutes=i),
            ),
        )

    readings = await temp_crud.get_readings_for_child(db, child.id, limit=3)
    assert len(readings) == 3
    assert readings[0].recorded_at >= readings[1].recorded_at >= readings[2].recorded_at


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_readings_for_child_returns_empty_when_none(db: AsyncSession):
    child = await create_child(db)
    readings = await temp_crud.get_readings_for_child(db, child.id)
    assert readings == []


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_readings_for_child_range_filters_by_hours(db: AsyncSession):
    child = await create_child(db)
    base = datetime.now(timezone.utc)

    times = [
        base - timedelta(hours=5),
        base - timedelta(hours=2),
        base - timedelta(minutes=30),
    ]
    for t in times:
        await temp_crud.create_temperature_reading(
            db,
            TemperatureCreate(
                child_id=child.id,
                sensor_id=None,
                value=37.5,
                range_status=None,
                status=None,
                recorded_at=t,
            ),
        )

    readings_last_3h = await temp_crud.get_readings_for_child_range(
        db, child.id, range_hours=3
    )
    assert len(readings_last_3h) == 2
    assert readings_last_3h[0].recorded_at <= readings_last_3h[1].recorded_at


# ---------- Service helpers: classify_range / classify_trend ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_classify_range_boundaries():
    assert classify_range(35.9) == "hypothermia"
    assert classify_range(36.0) == "low"
    assert classify_range(36.4) == "low"
    assert classify_range(36.5) == "normal"
    assert classify_range(37.9) == "normal"
    assert classify_range(38.0) == "fever"
    assert classify_range(38.9) == "fever"
    assert classify_range(39.0) == "high fever"
    assert classify_range(40.0) == "high fever"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_classify_trend_requires_at_least_three_readings():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, now),
        ReadingLike(37.2, now + timedelta(minutes=10)),
    ]
    assert classify_trend(readings) is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_classify_trend_detects_rapid_rising():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, now),
        ReadingLike(38.0, now + timedelta(minutes=30)),
        ReadingLike(39.5, now + timedelta(hours=1)),
    ]
    assert classify_trend(readings) == "rapidly rising"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_classify_trend_detects_rapid_dropping():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(39.0, now),
        ReadingLike(38.0, now + timedelta(minutes=30)),
        ReadingLike(36.0, now + timedelta(hours=1)),
    ]
    assert classify_trend(readings) == "rapidly dropping"


# ---------- Service: process_new_reading ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_process_new_reading_no_previous_normal_temperature(db: AsyncSession):
    child = await create_child(db)

    should_alert, range_status, trend_status = await process_new_reading(
        db,
        child_id=child.id,
        sensor_id=None,
        value=37.0,
    )

    assert range_status == "normal"
    assert trend_status is None
    assert should_alert is False


@pytest.mark.sociable
@pytest.mark.anyio
async def test_process_new_reading_high_fever_triggers_alert(db: AsyncSession):
    child = await create_child(db)

    should_alert, range_status, trend_status = await process_new_reading(
        db,
        child_id=child.id,
        sensor_id=None,
        value=39.2,
    )

    assert range_status == "high fever"
    assert should_alert is True


@pytest.mark.sociable
@pytest.mark.anyio
async def test_process_new_reading_rapid_rise_triggers_alert(db: AsyncSession):
    child = await create_child(db)

    # Bouw een korte historiek op via de echte service
    await process_new_reading(
        db,
        child_id=child.id,
        sensor_id=None,
        value=37.0,
    )
    await process_new_reading(
        db,
        child_id=child.id,
        sensor_id=None,
        value=37.5,
    )

    # Nieuwe meting met duidelijke stijging / hoge waarde
    should_alert, range_status, trend_status = await process_new_reading(
        db,
        child_id=child.id,
        sensor_id=None,
        value=39.0,
    )

    # We verwachten in elk geval een alert (via range óf trend)
    assert should_alert is True
    assert range_status in {"fever", "high fever", "hypothermia"}



# ---------- Router: POST /temperature/ ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_temperature_endpoint_happy_path(
    client: AsyncClient,
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child = await create_child(db)

    async def fake_process(db_arg, child_id: int, sensor_id: Optional[int], value: float, window_minutes: int = 60):
        assert child_id == child.id
        return False, "normal", "stable"

    async def fake_trigger(db_arg, child_id: int, range_status: str, trend_status: Optional[str]):
        raise AssertionError("Should not be called when should_alert is False")

    monkeypatch.setattr(
        "domains.temperature.router.process_new_reading", fake_process
    )
    monkeypatch.setattr(
        "domains.temperature.router.trigger_fever_alert", fake_trigger
    )

    payload = {
        "child_id": child.id,
        "sensor_id": None,
        "value": 37.3,
        "range_status": None,
        "status": None,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }

    resp = await client.post("/temperature/", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["child_id"] == child.id
    assert data["value"] == 37.3
    assert data["range_status"] == "normal"
    assert data["status"] == "stable"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_temperature_endpoint_triggers_alert_when_should_alert_true(
    client: AsyncClient,
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child = await create_child(db)

    async def fake_process(db_arg, child_id: int, sensor_id: Optional[int], value: float, window_minutes: int = 60):
        return True, "high fever", "rapidly rising"

    called = {"count": 0, "args": None}

    async def fake_trigger(db_arg, child_id: int, range_status: str, trend_status: Optional[str]):
        called["count"] += 1
        called["args"] = (child_id, range_status, trend_status)

    monkeypatch.setattr(
        "domains.temperature.router.process_new_reading", fake_process
    )
    monkeypatch.setattr(
        "domains.temperature.router.trigger_fever_alert", fake_trigger
    )

    payload = {
        "child_id": child.id,
        "sensor_id": None,
        "value": 39.0,
        "range_status": None,
        "status": None,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }

    resp = await client.post("/temperature/", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["range_status"] == "high fever"
    assert data["status"] == "rapidly rising"
    assert called["count"] == 1
    assert called["args"][0] == child.id
    assert called["args"][1] == "high fever"


# ---------- Router: GET /temperature/child/{child_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_readings_for_child_endpoint_without_range(
    client: AsyncClient,
    db: AsyncSession,
):
    child = await create_child(db)
    now = datetime.now(timezone.utc)

    for i in range(3):
        async with AsyncSessionLocal() as session:
            await temp_crud.create_temperature_reading(
                session,
                TemperatureCreate(
                    child_id=child.id,
                    sensor_id=None,
                    value=37.0 + i * 0.1,
                    range_status=None,
                    status=None,
                    recorded_at=now + timedelta(minutes=i),
                ),
            )

    resp = await client.get(f"/temperature/child/{child.id}", params={"limit": 2})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert len(data) == 2
    assert data[0]["recorded_at"] >= data[1]["recorded_at"]


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_readings_for_child_endpoint_with_range(
    client: AsyncClient,
    db: AsyncSession,
):
    child = await create_child(db)
    base = datetime.now(timezone.utc)

    async with AsyncSessionLocal() as session:
        for offset_hours in [5, 2, 1]:
            await temp_crud.create_temperature_reading(
                session,
                TemperatureCreate(
                    child_id=child.id,
                    sensor_id=None,
                    value=37.5,
                    range_status=None,
                    status=None,
                    recorded_at=base - timedelta(hours=offset_hours),
                ),
            )

    resp = await client.get(
        f"/temperature/child/{child.id}",
        params={"range_hours": 3},
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert len(data) == 2
