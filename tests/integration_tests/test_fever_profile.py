import pytest
import pytest_asyncio
from datetime import datetime, date
from typing import AsyncGenerator
from unittest.mock import AsyncMock, Mock, patch

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from db.base_class import Base
from db.session import get_db
from domains.children.models import Child
from domains.fever_profile.models import FeverProfile
from domains.fever_profile.router import router as fever_router  # pas aan naar jouw routermodule


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


# ---------- Async engine + sessionmaker ----------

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


# ---------- FastAPI app + get_db override ----------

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
    app.include_router(fever_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# ---------- Helpers: child + fever_profile in DB ----------

@pytest_asyncio.fixture
async def child(TestSessionLocal) -> Child:
    async with TestSessionLocal() as session:
        c = Child(
            name="Test Child",
            date_of_birth=date(2020, 1, 1),
            medical_history=None,
        )
        session.add(c)
        await session.flush()
        c.code = f"CHILD-{c.id}-TES"
        await session.commit()
        await session.refresh(c)
        return c


@pytest_asyncio.fixture
async def fever_profile(TestSessionLocal, child: Child) -> FeverProfile:
    async with TestSessionLocal() as session:
        fp = FeverProfile(
            child_id=child.id,
            peak_fever_start_hour=10,
            peak_fever_end_hour=14,
            peak_fever_frequency=0.5,
            hourly_fever_distribution={"10": 0.7},
            medication_effectiveness={},
            total_fever_episodes=3,
            avg_fever_duration_minutes=20.0,
            highest_recorded_temp=39.2,
            last_analyzed=datetime.utcnow().isoformat(),
            analysis_period_days=30,
        )
        session.add(fp)
        await session.commit()
        await session.refresh(fp)
        return fp


# ---------- GET /fever-profile/child/{child_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_fever_profile_happy_path(client: AsyncClient, fever_profile: FeverProfile):
    res = await client.get(f"/fever-profile/child/{fever_profile.child_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["child_id"] == fever_profile.child_id
    assert data["total_fever_episodes"] == 3
    assert data["peak_fever_start_hour"] == 10


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_fever_profile_not_found(client: AsyncClient, child: Child):
    res = await client.get(f"/fever-profile/child/{child.id}")
    assert res.status_code == 404
    assert "Run analysis first" in res.json()["detail"]


# ---------- POST /fever-profile/analyze ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_analyze_fever_profile_happy_path(client: AsyncClient, child: Child):
    fake_profile = Mock(
        id=1,
        child_id=child.id,
        total_fever_episodes=5,
        analysis_period_days=30,
        peak_fever_start_hour=None,
        peak_fever_end_hour=None,
        peak_fever_frequency=None,
        hourly_fever_distribution={},
        medication_effectiveness={},
        avg_fever_duration_minutes=None,
        highest_recorded_temp=None,
        last_analyzed=datetime.utcnow().isoformat(),
        date_created=datetime.utcnow(),
        date_modified=datetime.utcnow(),
    )

    # Patch op router-module, want daar is update_fever_profile_analysis geïmporteerd
    with patch(
        "domains.fever_profile.router.update_fever_profile_analysis",
        new=AsyncMock(return_value=fake_profile),
    ):
        payload = {
            "child_id": child.id,
            "analysis_period_days": 30,
            "min_fever_threshold": 38.0,
        }
        res = await client.post("/fever-profile/analyze", json=payload)

    assert res.status_code == 200
    data = res.json()
    assert data["child_id"] == child.id
    assert data["total_fever_episodes"] == 5


@pytest.mark.integration
@pytest.mark.anyio
async def test_analyze_fever_profile_validation_error(client: AsyncClient):
    res = await client.post(
        "/fever-profile/analyze",
        json={"analysis_period_days": 30, "min_fever_threshold": 38.0},
    )
    assert res.status_code == 422


# ---------- POST /fever-profile/child/{child_id}/refresh ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_refresh_fever_profile_happy_path(client: AsyncClient, child: Child):
    fake_profile = Mock(
        id=1,
        child_id=child.id,
        peak_fever_start_hour=9,
        peak_fever_end_hour=13,
        peak_fever_frequency=0.3,
        hourly_fever_distribution={"9": 0.4},
        medication_effectiveness={},
        total_fever_episodes=2,
        avg_fever_duration_minutes=15.0,
        highest_recorded_temp=39.0,
        last_analyzed=datetime.utcnow().isoformat(),
        analysis_period_days=14,
        date_created=datetime.utcnow(),
        date_modified=datetime.utcnow(),
    )

    with patch(
        "domains.fever_profile.router.update_fever_profile_analysis",
        new=AsyncMock(return_value=fake_profile),
    ):
        res = await client.post(
            f"/fever-profile/child/{child.id}/refresh",
            params={"analysis_period_days": 14, "min_fever_threshold": 38.5},
        )

    assert res.status_code == 200
    data = res.json()
    assert data["child_id"] == child.id
    assert data["analysis_period_days"] == 14


@pytest.mark.integration
@pytest.mark.anyio
async def test_refresh_fever_profile_invalid_query_params(client: AsyncClient, child: Child):
    # analysis_period_days < 1 → 422
    res = await client.post(
        f"/fever-profile/child/{child.id}/refresh",
        params={"analysis_period_days": 0, "min_fever_threshold": 38.0},
    )
    assert res.status_code == 422


# ---------- DELETE /fever-profile/child/{child_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_fever_profile_happy_path(client: AsyncClient, fever_profile: FeverProfile):
    res = await client.delete(f"/fever-profile/child/{fever_profile.child_id}")
    assert res.status_code == 204

    res2 = await client.get(f"/fever-profile/child/{fever_profile.child_id}")
    assert res2.status_code == 404


@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_fever_profile_not_found(client: AsyncClient, child: Child):
    res = await client.delete(f"/fever-profile/child/{child.id}")
    assert res.status_code == 404
    assert res.json()["detail"] == "Fever profile not found"


# ---------- Scheduler endpoints ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_scheduler_status_happy_path(client: AsyncClient):
    fake_scheduler = Mock()
    fake_scheduler._is_running = True
    fake_scheduler.mode = "daily"
    fake_job = Mock()
    fake_job.next_run_time = None
    fake_scheduler.scheduler.get_job.return_value = fake_job

    with patch(
        "domains.fever_profile.router.get_scheduler",
        return_value=fake_scheduler,
    ):
        res = await client.get("/fever-profile/scheduler/status")

    assert res.status_code == 200
    data = res.json()
    assert data["is_running"] is True
    assert data["mode"] == "daily"
    assert data["next_run"] is None


@pytest.mark.integration
@pytest.mark.anyio
async def test_switch_scheduler_mode_happy_path(client: AsyncClient):
    with patch(
        "domains.fever_profile.router.switch_scheduler_mode",
        new=Mock(),
    ) as mock_switch:
        res = await client.post(
            "/fever-profile/scheduler/switch-mode",
            params={"mode": "weekly"},
        )

    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["mode"] == "weekly"
    mock_switch.assert_called_once_with("weekly")


@pytest.mark.integration
@pytest.mark.anyio
async def test_switch_scheduler_mode_invalid_mode(client: AsyncClient):
    res = await client.post(
        "/fever-profile/scheduler/switch-mode",
        params={"mode": "monthly"},
    )
    assert res.status_code == 400
    assert "Mode must be 'daily' or 'weekly'" in res.json()["detail"]


@pytest.mark.integration
@pytest.mark.anyio
async def test_trigger_scheduler_now_happy_path(client: AsyncClient):
    with patch(
        "domains.fever_profile.router.trigger_manual_analysis",
        new=Mock(),
    ) as mock_trigger:
        res = await client.post("/fever-profile/scheduler/trigger-now")

    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    mock_trigger.assert_called_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_trigger_scheduler_now_failure(client: AsyncClient):
    with patch(
        "domains.fever_profile.router.trigger_manual_analysis",
        new=Mock(side_effect=RuntimeError("boom")),
    ):
        res = await client.post("/fever-profile/scheduler/trigger-now")

    assert res.status_code == 500
    assert "Failed to trigger analysis" in res.json()["detail"]
