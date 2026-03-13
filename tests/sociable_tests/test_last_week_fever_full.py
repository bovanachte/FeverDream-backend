# tests/sociable_tests/test_last_week_fever.py

import pytest
from datetime import datetime, timedelta, timezone, date
from typing import AsyncGenerator

from fastapi import FastAPI, status
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select

from db.base_class import Base
from db.session import get_db

from domains.last_week_fever.models import LastWeekFever
import domains.last_week_fever.crud as lwf_crud
from domains.last_week_fever.router import router as lwf_router
from domains.last_week_fever.service import build_last_week_data, FEVER_THRESHOLD
from domains.temperature.models import TemperatureReading
from domains.events.models import Event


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
    app.include_router(lwf_router)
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

def utc_dt(d: date, h: int = 12, m: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=timezone.utc)


def make_reading(child_id: int, d: date, value: float, h: int = 12) -> TemperatureReading:
    return TemperatureReading(
        child_id=child_id,
        value=value,
        recorded_at=utc_dt(d, h),
    )


def make_event(child_id: int, d: date, type_: str, h: int = 12) -> Event:
    return Event(
        child_id=child_id,
        type=type_,
        occurred_at=utc_dt(d, h),
    )


# ---------- Service: build_last_week_data ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_build_last_week_data_no_data_returns_defaults(db: AsyncSession):
    child_id = 1

    data = await build_last_week_data(db, child_id)

    assert data["fever_day_count"] == 0
    assert data["max_temp"] is None
    assert data["min_temp"] is None
    assert data["seizure_count"] == 0
    assert data["medication_count"] == 0


@pytest.mark.sociable
@pytest.mark.anyio
async def test_build_last_week_data_only_normal_temps(db: AsyncSession):
    child_id = 2
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=6)

    for i in range(7):
        d = start_date + timedelta(days=i)
        db.add(make_reading(child_id, d, 37.5))

    await db.commit()

    data = await build_last_week_data(db, child_id)

    assert data["fever_day_count"] == 0
    assert data["max_temp"] == 37.5
    assert data["min_temp"] == 37.5
    assert data["seizure_count"] == 0
    assert data["medication_count"] == 0


@pytest.mark.sociable
@pytest.mark.anyio
async def test_build_last_week_data_single_fever_day(db: AsyncSession):
    child_id = 3
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=6)

    d_normal = start_date + timedelta(days=1)
    d_fever = start_date + timedelta(days=3)

    db.add(make_reading(child_id, d_normal, FEVER_THRESHOLD - 0.2))
    db.add(make_reading(child_id, d_fever, FEVER_THRESHOLD + 0.3))
    await db.commit()

    data = await build_last_week_data(db, child_id)

    assert data["fever_day_count"] == 1
    assert data["max_temp"] == round(FEVER_THRESHOLD + 0.3, 2)
    assert data["min_temp"] == round(FEVER_THRESHOLD - 0.2, 2)


@pytest.mark.sociable
@pytest.mark.anyio
async def test_build_last_week_data_multiple_fever_days_and_events(db: AsyncSession):
    child_id = 4
    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=6)

    # 3 dagen koorts, 2 dagen normaal binnen window
    fever_days = [start_date + timedelta(days=i) for i in [0, 2, 4]]
    normal_days = [start_date + timedelta(days=i) for i in [1, 3]]

    for d in fever_days:
        db.add(make_reading(child_id, d, FEVER_THRESHOLD + 0.5))
    for d in normal_days:
        db.add(make_reading(child_id, d, FEVER_THRESHOLD - 0.5))

    # Events binnen window
    db.add(make_event(child_id, start_date + timedelta(days=1), "seizure"))
    db.add(make_event(child_id, start_date + timedelta(days=1), "medication"))
    db.add(make_event(child_id, start_date + timedelta(days=3), "medication"))

    # Event buiten window mag niet meetellen
    db.add(make_event(child_id, start_date - timedelta(days=2), "seizure"))

    await db.commit()

    data = await build_last_week_data(db, child_id)

    assert data["fever_day_count"] == 3
    assert data["seizure_count"] == 1
    assert data["medication_count"] == 2
    assert data["max_temp"] == round(FEVER_THRESHOLD + 0.5, 2)
    assert data["min_temp"] == round(FEVER_THRESHOLD - 0.5, 2)


# ---------- CRUD: get_last_week_fever / refresh_last_week_fever ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_last_week_fever_returns_none_when_missing(db: AsyncSession):
    res = await lwf_crud.get_last_week_fever(db, child_id=100)
    assert res is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_last_week_fever_creates_record_when_missing(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child_id = 101

    async def fake_build(db_arg, child_id_arg):
        assert db_arg is db
        assert child_id_arg == child_id
        return {
            "fever_day_count": 2,
            "max_temp": 39.1,
            "min_temp": 37.2,
            "seizure_count": 1,
            "medication_count": 3,
        }

    monkeypatch.setattr(lwf_crud, "build_last_week_data", fake_build)

    rec = await lwf_crud.refresh_last_week_fever(db, child_id)

    assert rec.id is not None
    assert rec.child_id == child_id
    assert rec.fever_day_count == 2
    assert rec.max_temp == 39.1
    assert rec.min_temp == 37.2
    assert rec.seizure_count == 1
    assert rec.medication_count == 3
    assert rec.last_updated is not None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_last_week_fever_updates_existing_record(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child_id = 102

    first_data = {
        "fever_day_count": 1,
        "max_temp": 38.5,
        "min_temp": 37.0,
        "seizure_count": 0,
        "medication_count": 1,
    }

    async def fake_build_first(db_arg, child_id_arg):
        return first_data

    monkeypatch.setattr(lwf_crud, "build_last_week_data", fake_build_first)
    rec1 = await lwf_crud.refresh_last_week_fever(db, child_id)

    second_data = {
        "fever_day_count": 3,
        "max_temp": 39.5,
        "min_temp": 36.5,
        "seizure_count": 2,
        "medication_count": 4,
    }

    async def fake_build_second(db_arg, child_id_arg):
        return second_data

    monkeypatch.setattr(lwf_crud, "build_last_week_data", fake_build_second)
    rec2 = await lwf_crud.refresh_last_week_fever(db, child_id)

    assert rec2.id == rec1.id
    assert rec2.fever_day_count == 3
    assert rec2.max_temp == 39.5
    assert rec2.min_temp == 36.5
    assert rec2.seizure_count == 2
    assert rec2.medication_count == 4
    assert rec2.last_updated is not None


# ---------- Router: GET /last-week-fever/child/{id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_last_week_fever_endpoint_not_found(client: AsyncClient):
    resp = await client.get("/last-week-fever/child/9999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert "Trigger a refresh first" in resp.json()["detail"]


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_last_week_fever_endpoint_after_refresh(client: AsyncClient):
    child_id = 200

    resp_refresh = await client.post(f"/last-week-fever/child/{child_id}/refresh")
    assert resp_refresh.status_code == status.HTTP_200_OK, resp_refresh.text

    resp = await client.get(f"/last-week-fever/child/{child_id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["child_id"] == child_id
    assert "id" in data
    assert "date_created" in data
    assert "date_modified" in data
    assert data["fever_day_count"] >= 0
    assert data["seizure_count"] >= 0
    assert data["medication_count"] >= 0


# ---------- Router: POST /last-week-fever/child/{id}/refresh ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_last_week_fever_endpoint_creates_record(client: AsyncClient):
    child_id = 201

    resp = await client.post(f"/last-week-fever/child/{child_id}/refresh")
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["child_id"] == child_id
    assert data["id"] is not None
    assert data["last_updated"] is not None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_last_week_fever_endpoint_idempotent(client: AsyncClient):
    child_id = 202

    resp1 = await client.post(f"/last-week-fever/child/{child_id}/refresh")
    assert resp1.status_code == status.HTTP_200_OK
    data1 = resp1.json()

    resp2 = await client.post(f"/last-week-fever/child/{child_id}/refresh")
    assert resp2.status_code == status.HTTP_200_OK
    data2 = resp2.json()

    assert data1["id"] == data2["id"]
    assert data2["last_updated"] is not None
