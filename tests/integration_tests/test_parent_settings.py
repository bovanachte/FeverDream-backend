import pytest
import pytest_asyncio
from typing import AsyncGenerator

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from db.base_class import Base
from db.session import get_db
from domains.parents.models import ParentProfile
from domains.parent_settings.models import ParentSettings
from domains.parent_settings.router import router as settings_router  # pas pad aan naar jouw router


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
    app.include_router(settings_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# ---------- Helper om unieke parents te maken per test ----------

async def create_parent(session_factory, user_id: str) -> ParentProfile:
    async with session_factory() as session:
        p = ParentProfile(
            user_id=user_id,
            name="Test Parent",
        )
        session.add(p)
        await session.commit()
        await session.refresh(p)
        return p


async def create_parent_settings(session_factory, parent: ParentProfile) -> ParentSettings:
    async with session_factory() as session:
        s = ParentSettings(
            parent_id=parent.id,
            preferred_language="Dutch",
            temperature_unit="C",
            push_notifications=True,
            quiet_hours="21:00 - 07:00",
            attention_temp=37.8,
            fever_temp=38.3,
            high_fever_temp=39.0,
            low_temp=35.2,
            rapid_rise_alert=True,
            rapid_drop_alert=True,
            repeat_alerts="Every 30 minutes",
        )
        session.add(s)
        await session.commit()
        await session.refresh(s)
        return s


# ---------- GET /parents/settings/{user_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_settings_creates_defaults_when_missing(
    client: AsyncClient, TestSessionLocal
):
    parent = await create_parent(TestSessionLocal, user_id="user-defaults")
    res = await client.get(f"/parents/settings/{parent.user_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["parent_id"] == parent.id
    assert data["preferred_language"] == "English"
    assert data["temperature_unit"] == "C"
    assert data["push_notifications"] is True


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_settings_returns_existing(
    client: AsyncClient, TestSessionLocal
):
    parent = await create_parent(TestSessionLocal, user_id="user-existing")
    settings = await create_parent_settings(TestSessionLocal, parent)

    res = await client.get(f"/parents/settings/{parent.user_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == settings.id
    assert data["preferred_language"] == "Dutch"
    assert data["repeat_alerts"] == "Every 30 minutes"


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_settings_parent_not_found(client: AsyncClient):
    res = await client.get("/parents/settings/non-existing-user")
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


# ---------- PATCH /parents/settings/{user_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_update_settings_happy_path(
    client: AsyncClient, TestSessionLocal
):
    parent = await create_parent(TestSessionLocal, user_id="user-update")
    settings = await create_parent_settings(TestSessionLocal, parent)

    payload = {
        "preferred_language": "French",
        "push_notifications": False,
        "fever_temp": 38.5,
    }

    res = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["preferred_language"] == "French"
    assert data["push_notifications"] is False
    assert data["fever_temp"] == 38.5
    assert data["temperature_unit"] == settings.temperature_unit


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_settings_creates_when_missing(
    client: AsyncClient, TestSessionLocal
):
    parent = await create_parent(TestSessionLocal, user_id="user-create")

    payload = {
        "preferred_language": "Spanish",
        "repeat_alerts": "Hourly",
    }

    res = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["parent_id"] == parent.id
    assert data["preferred_language"] == "Spanish"
    assert data["repeat_alerts"] == "Hourly"


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_settings_parent_not_found(client: AsyncClient):
    payload = {"preferred_language": "German"}
    res = await client.patch("/parents/settings/unknown-user", json=payload)
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_settings_partial_update(
    client: AsyncClient, TestSessionLocal
):
    parent = await create_parent(TestSessionLocal, user_id="user-partial")
    settings = await create_parent_settings(TestSessionLocal, parent)

    payload = {
        "rapid_drop_alert": True,
    }

    res = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["rapid_drop_alert"] is True
    assert data["rapid_rise_alert"] == settings.rapid_rise_alert
    assert data["fever_temp"] == settings.fever_temp


# ---------- CRUD: get_settings_by_user_id edge ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_settings_by_user_id_when_no_parent(TestSessionLocal):
    from domains.parent_settings.crud import get_settings_by_user_id

    async with TestSessionLocal() as session:
        settings = await get_settings_by_user_id(session, user_id="nobody")
    assert settings is None
