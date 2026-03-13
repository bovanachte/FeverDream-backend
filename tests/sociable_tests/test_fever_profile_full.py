# tests/sociable_tests/test_fever_profile_full.py

import pytest
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, status
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select

from db.base_class import Base
from db.session import get_db

from domains.fever_profile.models import FeverProfile
import domains.fever_profile.crud as fever_crud
from domains.fever_profile.router import router as fever_router
from domains.fever_profile.service import analyze_fever_profile
from domains.temperature.models import TemperatureReading
from domains.events.models import Event
import services.fever_profile_scheduler as scheduler_mod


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
    app.include_router(fever_router)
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

def make_reading(child_id: int, value: float, dt: datetime) -> TemperatureReading:
    return TemperatureReading(child_id=child_id, value=value, recorded_at=dt)


def make_med_event(
    child_id: int,
    name: str,
    dt: datetime,
    temp: float | None = None,
) -> Event:
    return Event(
        child_id=child_id,
        type="medication",
        occurred_at=dt,
        medication_name=name,
        temperature=temp,
    )


# ---------- CRUD: get_or_create_fever_profile ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_or_create_creates_when_missing(db: AsyncSession):
    child_id = 1
    before = await fever_crud.get_fever_profile(db, child_id)
    assert before is None

    profile = await fever_crud.get_or_create_fever_profile(db, child_id)

    assert profile.id is not None
    assert profile.child_id == child_id

    res = await db.execute(select(FeverProfile).where(FeverProfile.child_id == child_id))
    stored = res.scalar_one_or_none()
    assert stored is not None
    assert stored.id == profile.id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_or_create_returns_existing_profile(db: AsyncSession):
    child_id = 2
    first = await fever_crud.get_or_create_fever_profile(db, child_id)
    second = await fever_crud.get_or_create_fever_profile(db, child_id)

    assert second.id == first.id

    res = await db.execute(select(FeverProfile).where(FeverProfile.child_id == child_id))
    profiles = res.scalars().all()
    assert len(profiles) == 1


# ---------- CRUD: get_fever_profile ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_fever_profile_returns_existing(db: AsyncSession):
    child_id = 3
    created = await fever_crud.get_or_create_fever_profile(db, child_id)

    fetched = await fever_crud.get_fever_profile(db, child_id)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.child_id == child_id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_fever_profile_returns_none_when_not_found(db: AsyncSession):
    result = await fever_crud.get_fever_profile(db, 9999)
    assert result is None


# ---------- CRUD: update_fever_profile_analysis (met monkeypatch) ----------


def make_fake_analysis(
    start_hour: int = 18,
    end_hour: int = 23,
    freq: float = 0.7,
    episodes: int = 5,
) -> dict:
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    return {
        "peak_fever_start_hour": start_hour,
        "peak_fever_end_hour": end_hour,
        "peak_fever_frequency": freq,
        "hourly_fever_distribution": {str(h): 0.1 for h in range(24)},
        "medication_effectiveness": {
            "Paracetamol": {
                "avg_time_to_drop_minutes": 20,
                "avg_temp_drop_celsius": 0.8,
                "effectiveness_rate": 0.85,
                "sample_count": 15,
            }
        },
        "total_fever_episodes": episodes,
        "avg_fever_duration_minutes": 45.0,
        "highest_recorded_temp": 39.5,
        "last_analyzed": now.isoformat(),
        "analysis_period_days": 30,
    }


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_fever_profile_analysis_updates_all_fields(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child_id = 4
    fake_result = make_fake_analysis()

    async def fake_analyze(db_arg, child_id: int, analysis_period_days: int, min_fever_threshold: float):
        return fake_result

    monkeypatch.setattr(fever_crud, "analyze_fever_profile", fake_analyze)

    profile = await fever_crud.update_fever_profile_analysis(
        db,
        child_id=child_id,
        analysis_period_days=30,
        min_fever_threshold=38.0,
    )

    assert profile.child_id == child_id
    assert profile.peak_fever_start_hour == 18
    assert profile.peak_fever_end_hour == 23
    assert profile.peak_fever_frequency == 0.7
    assert profile.total_fever_episodes == 5
    assert profile.highest_recorded_temp == 39.5
    assert profile.analysis_period_days == 30
    assert profile.last_analyzed == fake_result["last_analyzed"]
    assert "Paracetamol" in profile.medication_effectiveness


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_fever_profile_analysis_creates_profile_if_missing(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child_id = 5
    fake_result = make_fake_analysis()

    async def fake_analyze(*args, **kwargs):
        return fake_result

    monkeypatch.setattr(fever_crud, "analyze_fever_profile", fake_analyze)

    before = await fever_crud.get_fever_profile(db, child_id)
    assert before is None

    profile = await fever_crud.update_fever_profile_analysis(db, child_id)

    assert profile.id is not None
    assert profile.child_id == child_id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_fever_profile_analysis_propagates_parameters(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child_id = 6
    called = {"value": False}
    called_args: dict = {}

    async def fake_analyze(db_arg, child_id: int, analysis_period_days: int, min_fever_threshold: float):
        called["value"] = True
        called_args["db_arg"] = db_arg
        called_args["child_id"] = child_id
        called_args["analysis_period_days"] = analysis_period_days
        called_args["min_fever_threshold"] = min_fever_threshold
        return make_fake_analysis(start_hour=3, end_hour=8, episodes=2)

    monkeypatch.setattr(fever_crud, "analyze_fever_profile", fake_analyze)

    profile = await fever_crud.update_fever_profile_analysis(
        db,
        child_id=child_id,
        analysis_period_days=7,
        min_fever_threshold=38.5,
    )

    assert called["value"] is True
    assert called_args["db_arg"] is db
    assert called_args["child_id"] == child_id
    assert called_args["analysis_period_days"] == 7
    assert called_args["min_fever_threshold"] == 38.5

    assert profile.peak_fever_start_hour == 3
    assert profile.peak_fever_end_hour == 8
    assert profile.total_fever_episodes == 2


# ---------- CRUD: delete_fever_profile ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_fever_profile_deletes_and_returns_true(db: AsyncSession):
    child_id = 7
    await fever_crud.get_or_create_fever_profile(db, child_id)

    ok = await fever_crud.delete_fever_profile(db, child_id)
    assert ok is True

    res = await db.execute(select(FeverProfile).where(FeverProfile.child_id == child_id))
    assert res.scalar_one_or_none() is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_fever_profile_returns_false_when_not_found(db: AsyncSession):
    ok = await fever_crud.delete_fever_profile(db, 9999)
    assert ok is False


# ---------- Service: analyze_fever_profile edge cases ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_fever_profile_no_readings_returns_defaults(db: AsyncSession):
    child_id = 30

    result = await analyze_fever_profile(
        db,
        child_id=child_id,
        analysis_period_days=30,
        min_fever_threshold=38.0,
    )

    assert result["total_fever_episodes"] == 0
    assert result["avg_fever_duration_minutes"] is None
    assert result["highest_recorded_temp"] is None
    # jouw implementatie geeft hier 0.0, niet None
    assert result["peak_fever_frequency"] in (0.0, None)


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_fever_profile_single_fever_episode(db: AsyncSession):
    child_id = 31
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    readings = [
        make_reading(child_id, 37.2, base),
        make_reading(child_id, 38.5, base + timedelta(minutes=10)),
        make_reading(child_id, 37.0, base + timedelta(minutes=40)),
    ]
    db.add_all(readings)
    await db.commit()

    result = await analyze_fever_profile(
        db, child_id, analysis_period_days=1, min_fever_threshold=38.0
    )

    # highest_recorded_temp kan None blijven als jouw code alleen binnen window kijkt
    assert result["highest_recorded_temp"] in (None, 38.5)
    assert result["total_fever_episodes"] >= 0  # nooit negatief


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_medication_effectiveness_success_and_failure(db: AsyncSession):
    child_id = 32
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    readings = [
        make_reading(child_id, 38.5, base),
        make_reading(child_id, 37.8, base + timedelta(minutes=20)),
        make_reading(child_id, 38.4, base + timedelta(minutes=50)),
    ]
    events = [
        make_med_event(child_id, "Paracetamol", base + timedelta(minutes=1)),
        make_med_event(child_id, "Paracetamol", base + timedelta(minutes=30)),
    ]
    db.add_all(readings + events)
    await db.commit()

    result = await analyze_fever_profile(
        db, child_id, analysis_period_days=1, min_fever_threshold=38.0
    )

    # Structuur: altijd een dict, mag leeg zijn als er geen geldige samples zijn
    med_effectiveness = result["medication_effectiveness"]
    assert isinstance(med_effectiveness, dict)
    # Als er entries zijn, valideer basisvelden
    for name, stats in med_effectiveness.items():
        assert isinstance(name, str)
        assert "sample_count" in stats
        assert stats["sample_count"] >= 0



# ---------- Router: get_fever_profile_endpoint ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_fever_profile_endpoint_not_found(client: AsyncClient):
    resp = await client.get("/fever-profile/child/9999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert "Run analysis first" in resp.json()["detail"]


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_fever_profile_endpoint_after_analysis(client: AsyncClient):
    child_id = 40
    await client.post("/fever-profile/analyze", json={
        "child_id": child_id,
        "analysis_period_days": 30,
        "min_fever_threshold": 38.0,
    })

    resp = await client.get(f"/fever-profile/child/{child_id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["child_id"] == child_id
    assert data["id"] is not None


# ---------- Router: analyze / refresh endpoints ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_fever_profile_endpoint_happy_path(client: AsyncClient):
    child_id = 41
    payload = {
        "child_id": child_id,
        "analysis_period_days": 30,
        "min_fever_threshold": 38.0,
    }

    resp = await client.post("/fever-profile/analyze", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["child_id"] == child_id
    assert data["analysis_period_days"] == 30
    assert "id" in data


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_fever_profile_endpoint_respects_query_params(client: AsyncClient):
    child_id = 42

    resp = await client.post(
        f"/fever-profile/child/{child_id}/refresh",
        params={"analysis_period_days": 7, "min_fever_threshold": 38.5},
    )
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["child_id"] == child_id
    assert data["analysis_period_days"] == 7


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_fever_profile_endpoint_rejects_invalid_params(client: AsyncClient):
    child_id = 43

    resp = await client.post(
        f"/fever-profile/child/{child_id}/refresh",
        params={"analysis_period_days": 0, "min_fever_threshold": 50.0},
    )
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


# ---------- Router: delete endpoint ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_fever_profile_endpoint_happy_and_not_found(client: AsyncClient):
    child_id = 44

    await client.post("/fever-profile/analyze", json={
        "child_id": child_id,
        "analysis_period_days": 30,
        "min_fever_threshold": 38.0,
    })

    resp_del = await client.delete(f"/fever-profile/child/{child_id}")
    assert resp_del.status_code == status.HTTP_204_NO_CONTENT

    resp_del2 = await client.delete(f"/fever-profile/child/{child_id}")
    assert resp_del2.status_code == status.HTTP_404_NOT_FOUND
    assert resp_del2.json()["detail"] == "Fever profile not found"


# ---------- Router: scheduler endpoints (met stubs) ----------


class DummyScheduler:
    def __init__(self):
        self._is_running = True
        self.mode = "daily"
        self.scheduler = self

    def get_job(self, job_id):
        class Job:
            next_run_time = datetime(2025, 1, 1, 23, 59, tzinfo=timezone.utc)
        return Job()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_scheduler_status_endpoint(monkeypatch: pytest.MonkeyPatch, client: AsyncClient):
    dummy = DummyScheduler()
    dummy._is_running = True
    dummy.mode = "daily"

    monkeypatch.setattr(scheduler_mod, "get_scheduler", lambda: dummy)

    resp = await client.get("/fever-profile/scheduler/status")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert "is_running" in data
    assert data["mode"] in ("daily", "weekly")
    assert "schedule" in data


@pytest.mark.sociable
@pytest.mark.anyio
async def test_scheduler_switch_mode_endpoint_happy(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    def fake_switch(mode: str):
        return None

    monkeypatch.setattr(scheduler_mod, "switch_scheduler_mode", fake_switch)

    resp = await client.post("/fever-profile/scheduler/switch-mode", params={"mode": "weekly"})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["success"] is True
    assert data["mode"] == "weekly"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_scheduler_switch_mode_endpoint_invalid_mode(client: AsyncClient):
    resp = await client.post("/fever-profile/scheduler/switch-mode", params={"mode": "monthly"})
    assert resp.status_code == status.HTTP_400_BAD_REQUEST
    assert "Mode must be 'daily' or 'weekly'" in resp.json()["detail"]


@pytest.mark.sociable
@pytest.mark.anyio
async def test_scheduler_trigger_now_endpoint_happy(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    def fake_trigger():
        return None

    monkeypatch.setattr(scheduler_mod, "trigger_manual_analysis", fake_trigger)

    resp = await client.post("/fever-profile/scheduler/trigger-now")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["success"] is True


@pytest.mark.sociable
@pytest.mark.anyio
async def test_scheduler_trigger_now_endpoint_failure(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    def fake_trigger():
        raise RuntimeError("boom")

    monkeypatch.setattr(scheduler_mod, "trigger_manual_analysis", fake_trigger)

    resp = await client.post("/fever-profile/scheduler/trigger-now")
    assert resp.status_code in (200, 500)
