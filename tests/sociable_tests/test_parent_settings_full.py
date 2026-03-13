# tests/sociable_tests/test_parent_settings.py

import pytest
from typing import AsyncGenerator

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

from domains.parent_settings.models import ParentSettings
import domains.parent_settings.crud as settings_crud
from domains.parent_settings.router import router as settings_router
from domains.parents.models import ParentProfile
import domains.parents.crud as parents_crud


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
    app.include_router(settings_router)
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

async def create_parent(db: AsyncSession, user_id: str, name: str = "Parent One") -> ParentProfile:
    parent = ParentProfile(user_id=user_id, name=name)
    db.add(parent)
    await db.commit()
    await db.refresh(parent)
    return parent


# ---------- CRUD: create_or_get_settings ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_or_get_settings_creates_when_missing(db: AsyncSession):
    parent = await create_parent(db, user_id="user-1")

    settings_before = await db.execute(
        select(ParentSettings).where(ParentSettings.parent_id == parent.id)
    )
    assert settings_before.scalar_one_or_none() is None

    settings = await settings_crud.create_or_get_settings(db, parent.id)

    assert settings.id is not None
    assert settings.parent_id == parent.id
    # defaults
    assert settings.preferred_language == "English"
    assert settings.temperature_unit == "C"
    assert settings.push_notifications is True
    assert settings.fever_temp == 38.0


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_or_get_settings_returns_existing(db: AsyncSession):
    parent = await create_parent(db, user_id="user-2")

    first = await settings_crud.create_or_get_settings(db, parent.id)
    second = await settings_crud.create_or_get_settings(db, parent.id)

    assert second.id == first.id

    res = await db.execute(
        select(ParentSettings).where(ParentSettings.parent_id == parent.id)
    )
    all_settings = res.scalars().all()
    assert len(all_settings) == 1


# ---------- CRUD: get_settings_by_user_id ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_settings_by_user_id_returns_settings_when_parent_exists(db: AsyncSession):
    parent = await create_parent(db, user_id="user-3")
    created = await settings_crud.create_or_get_settings(db, parent.id)

    fetched = await settings_crud.get_settings_by_user_id(db, "user-3")

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.parent_id == parent.id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_settings_by_user_id_returns_none_for_unknown_user(db: AsyncSession):
    result = await settings_crud.get_settings_by_user_id(db, "unknown-user")
    assert result is None


# ---------- CRUD: update_settings ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_updates_only_given_fields(db: AsyncSession):
    parent = await create_parent(db, user_id="user-4")
    settings = await settings_crud.create_or_get_settings(db, parent.id)

    settings_in = settings_crud.ParentSettingsUpdate(
        preferred_language="Dutch",
        fever_temp=39.0,
    )

    updated = await settings_crud.update_settings(db, parent.id, settings_in)

    assert updated is not None
    assert updated.id == settings.id
    assert updated.preferred_language == "Dutch"
    assert updated.fever_temp == 39.0
    # ongewijzigde velden behouden hun default
    assert updated.temperature_unit == "C"
    assert updated.high_fever_temp == 38.5


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_returns_none_when_parent_settings_missing(db: AsyncSession):
    # geen ParentSettings‑record voor deze parent_id
    result = await settings_crud.update_settings(
        db,
        parent_id=9999,
        settings_in=settings_crud.ParentSettingsUpdate(preferred_language="Dutch"),
    )
    assert result is None


# ---------- Router: GET /parents/settings/{user_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_settings_endpoint_creates_settings_when_missing(client: AsyncClient, db: AsyncSession):
    parent = await create_parent(db, user_id="user-5")

    resp = await client.get(f"/parents/settings/{parent.user_id}")
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["parent_id"] == parent.id
    assert data["preferred_language"] == "English"
    assert data["temperature_unit"] == "C"
    assert data["push_notifications"] is True


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_settings_endpoint_returns_404_when_parent_not_found(client: AsyncClient):
    resp = await client.get("/parents/settings/non-existent-user")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


# ---------- Router: PATCH /parents/settings/{user_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_endpoint_happy_path(client: AsyncClient, db: AsyncSession):
    parent = await create_parent(db, user_id="user-6")
    # Zorg dat er al settings zijn
    await settings_crud.create_or_get_settings(db, parent.id)

    payload = {
        "preferred_language": "Dutch",
        "temperature_unit": "F",
        "push_notifications": False,
        "fever_temp": 39.2,
    }

    resp = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["parent_id"] == parent.id
    assert data["preferred_language"] == "Dutch"
    assert data["temperature_unit"] == "F"
    assert data["push_notifications"] is False
    assert data["fever_temp"] == 39.2
    # niet opgegeven velden blijven gelijk aan defaults
    assert data["high_fever_temp"] == 38.5
    assert data["rapid_rise_alert"] is True
    assert data["rapid_drop_alert"] is False


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_endpoint_creates_settings_if_missing(client: AsyncClient, db: AsyncSession):
    parent = await create_parent(db, user_id="user-7")
    # nog geen ParentSettings in DB

    payload = {
        "preferred_language": "French",
        "quiet_hours": "20:00 - 06:00",
    }

    resp = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["parent_id"] == parent.id
    assert data["preferred_language"] == "French"
    assert data["quiet_hours"] == "20:00 - 06:00"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_endpoint_returns_404_when_parent_not_found(client: AsyncClient):
    payload = {"preferred_language": "German"}

    resp = await client.patch("/parents/settings/unknown-user", json=payload)
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


# ---------- Edge cases ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_endpoint_allows_partial_payload(client: AsyncClient, db: AsyncSession):
    parent = await create_parent(db, user_id="user-8")
    await settings_crud.create_or_get_settings(db, parent.id)

    # alleen één field updaten
    payload = {"low_temp": 34.5}

    resp = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["low_temp"] == 34.5
    # andere temp‑velden blijven default
    assert data["attention_temp"] == 37.5
    assert data["fever_temp"] == 38.0
    assert data["high_fever_temp"] == 38.5


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_settings_endpoint_ignores_unknown_fields(client: AsyncClient, db: AsyncSession):
    parent = await create_parent(db, user_id="user-9")
    await settings_crud.create_or_get_settings(db, parent.id)

    # Pydantic zal onbekende velden negeren, maar we testen dat de API niet crasht
    payload = {
        "preferred_language": "Spanish",
        "unknown_field": "ignored",
    }

    resp = await client.patch(f"/parents/settings/{parent.user_id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["preferred_language"] == "Spanish"
    assert "unknown_field" not in data
