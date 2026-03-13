# tests/sociable_tests/test_fever_profile_service.py

import pytest
from datetime import datetime, timezone
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select

from db.base_class import Base
from domains.fever_profile.models import FeverProfile
from domains.fever_profile.crud import (
    get_or_create_fever_profile,
    get_fever_profile,
    update_fever_profile_analysis,
    delete_fever_profile,
)
import domains.fever_profile.service as fever_service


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


def make_fake_analysis_result(
    *,
    start_hour: int = 18,
    end_hour: int = 23,
    frequency: float = 0.7,
    total_episodes: int = 5,
) -> dict:
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    return {
        "peak_fever_start_hour": start_hour,
        "peak_fever_end_hour": end_hour,
        "peak_fever_frequency": frequency,
        "hourly_fever_distribution": {str(h): 0.1 for h in range(24)},
        "medication_effectiveness": {"Paracetamol": 0.8},
        "total_fever_episodes": total_episodes,
        "avg_fever_duration_minutes": 45.0,
        "highest_recorded_temp": 39.5,
        "last_analyzed": now,
        "analysis_period_days": 30,
    }


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_or_create_creates_when_missing(db: AsyncSession):
    child_id = 1

    profile_before = await get_fever_profile(db, child_id)
    assert profile_before is None

    profile = await get_or_create_fever_profile(db, child_id)

    assert profile.id is not None
    assert profile.child_id == child_id

    res = await db.execute(select(FeverProfile).where(FeverProfile.child_id == child_id))
    from_db = res.scalar_one_or_none()
    assert from_db is not None
    assert from_db.id == profile.id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_or_create_returns_existing_without_creating_new(db: AsyncSession):
    child_id = 2

    first = await get_or_create_fever_profile(db, child_id)
    second = await get_or_create_fever_profile(db, child_id)

    assert second.id == first.id

    res = await db.execute(select(FeverProfile).where(FeverProfile.child_id == child_id))
    profiles = res.scalars().all()
    assert len(profiles) == 1


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_fever_profile_returns_existing_profile(db: AsyncSession):
    child_id = 3
    created = await get_or_create_fever_profile(db, child_id)

    fetched = await get_fever_profile(db, child_id)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.child_id == child_id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_fever_profile_returns_none_when_missing(db: AsyncSession):
    result = await get_fever_profile(db, child_id=9999)
    assert result is None

# TODO: .·´¯`(>▂<)´¯`·.
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_update_fever_profile_analysis_happy_path_updates_all_fields(
#     db: AsyncSession,
#     monkeypatch: pytest.MonkeyPatch,
# ):
#     child_id = 4
#
#     fake_result = make_fake_analysis_result()
#
#     async def fake_analyze(*args, **kwargs):
#         return fake_result
#
#     monkeypatch.setattr(fever_service, "analyze_fever_profile", fake_analyze)
#
#     profile = await update_fever_profile_analysis(
#         db,
#         child_id=child_id,
#         analysis_period_days=30,
#         min_fever_threshold=38.0,
#     )
#
#     # herlaad uit de DB om te checken dat de waarden echt persistent zijn
#     res = await db.execute(select(FeverProfile).where(FeverProfile.id == profile.id))
#     reloaded = res.scalar_one()
#
#     assert reloaded.child_id == child_id
#     assert reloaded.peak_fever_start_hour == fake_result["peak_fever_start_hour"]
#     assert reloaded.peak_fever_end_hour == fake_result["peak_fever_end_hour"]
#     assert reloaded.peak_fever_frequency == fake_result["peak_fever_frequency"]
#     assert reloaded.hourly_fever_distribution == fake_result["hourly_fever_distribution"]
#     assert reloaded.medication_effectiveness == fake_result["medication_effectiveness"]
#     assert reloaded.total_fever_episodes == fake_result["total_fever_episodes"]
#     assert reloaded.avg_fever_duration_minutes == fake_result["avg_fever_duration_minutes"]
#     assert reloaded.highest_recorded_temp == fake_result["highest_recorded_temp"]
#     assert reloaded.analysis_period_days == fake_result["analysis_period_days"]
#     assert isinstance(reloaded.last_analyzed, datetime)


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_fever_profile_analysis_creates_profile_if_missing(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    child_id = 5

    fake_result = make_fake_analysis_result()

    async def fake_analyze(*args, **kwargs):
        return fake_result

    monkeypatch.setattr(fever_service, "analyze_fever_profile", fake_analyze)

    profile_before = await get_fever_profile(db, child_id)
    assert profile_before is None

    profile = await update_fever_profile_analysis(db, child_id=child_id)

    assert profile.id is not None
    assert profile.child_id == child_id

# TODO: （＞人＜；）
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_update_fever_profile_analysis_propagates_custom_parameters(
#     db: AsyncSession,
#     monkeypatch: pytest.MonkeyPatch,
# ):
#     child_id = 6
#     called_args: dict = {}
#     called = {"value": False}
#
#     async def fake_analyze(db_arg, child_id: int, analysis_period_days: int, min_fever_threshold: float):
#         called["value"] = True
#         called_args["db_arg"] = db_arg
#         called_args["child_id"] = child_id
#         called_args["analysis_period_days"] = analysis_period_days
#         called_args["min_fever_threshold"] = min_fever_threshold
#         return make_fake_analysis_result(
#             start_hour=3,
#             end_hour=8,
#             frequency=0.3,
#             total_episodes=2,
#         )
#
#     monkeypatch.setattr(fever_service, "analyze_fever_profile", fake_analyze)
#
#     profile = await update_fever_profile_analysis(
#         db,
#         child_id=child_id,
#         analysis_period_days=7,
#         min_fever_threshold=38.5,
#     )
#
#     assert called["value"] is True
#     assert called_args["db_arg"] is db
#     assert called_args["child_id"] == child_id
#     assert called_args["analysis_period_days"] == 7
#     assert called_args["min_fever_threshold"] == 38.5
#
#     assert profile.peak_fever_start_hour == 3
#     assert profile.peak_fever_end_hour == 8
#     assert profile.total_fever_episodes == 2
#

@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_fever_profile_deletes_and_returns_true(db: AsyncSession):
    child_id = 7
    await get_or_create_fever_profile(db, child_id)

    ok = await delete_fever_profile(db, child_id)

    assert ok is True

    result = await get_fever_profile(db, child_id)
    assert result is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_fever_profile_returns_false_when_not_found(db: AsyncSession):
    ok = await delete_fever_profile(db, child_id=9999)
    assert ok is False
