# tests/sociable_tests/test_events_router.py

import pytest
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, status
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from db.base_class import Base
from db.session import get_db
from domains.events.router import router as events_router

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


async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        finally:
            await session.close()


async def create_test_app() -> FastAPI:
    app = FastAPI()
    app.include_router(events_router)  # prefix="/events" zit in de router

    app.dependency_overrides[get_db] = override_get_db

    # Tabellen aanmaken voor tests
    async with engine_test.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    return app


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    app = await create_test_app()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_event_endpoint_happy_path_note(client: AsyncClient):
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc).isoformat()

    payload = {
        "child_id": 1,
        "type": "note",
        "description": "Child felt warm",
        "occurred_at": ts,
    }

    resp = await client.post("/events/", json=payload)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    data = resp.json()

    assert data["id"] >= 1
    assert data["child_id"] == 1
    assert data["type"] == "note"
    assert data["description"] == "Child felt warm"

    returned_dt = datetime.fromisoformat(data["occurred_at"])
    expected_dt = datetime.fromisoformat(ts)

    # maak beide naive voor vergelijking
    returned_naive = returned_dt.replace(tzinfo=None)
    expected_naive = expected_dt.replace(tzinfo=None)

    assert returned_naive == expected_naive


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_event_endpoint_medication_with_extra_fields(client: AsyncClient):
    ts = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc).isoformat()

    payload = {
        "child_id": 1,
        "type": "medication",
        "occurred_at": ts,
        "temperature": 38.2,
        "medication_name": "Paracetamol",
        "medication_dose": "125mg",
    }

    resp = await client.post("/events/", json=payload)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    data = resp.json()

    assert data["type"] == "medication"
    assert data["temperature"] == 38.2
    assert data["medication_name"] == "Paracetamol"
    assert data["medication_dose"] == "125mg"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_event_endpoint_happy_path(client: AsyncClient):
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc).isoformat()

    resp_create = await client.post(
        "/events/",
        json={
            "child_id": 2,
            "type": "note",
            "occurred_at": ts,
            "description": "Test",
        },
    )
    assert resp_create.status_code == status.HTTP_201_CREATED, resp_create.text
    created = resp_create.json()
    event_id = created["id"]

    resp = await client.get(f"/events/{event_id}")
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()
    assert data["id"] == event_id
    assert data["child_id"] == 2


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_event_endpoint_not_found(client: AsyncClient):
    resp = await client.get("/events/999999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND, resp.text
    assert resp.json()["detail"] == "Event not found"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_events_for_child_endpoint_happy_path_with_limit(client: AsyncClient):
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    for i in range(3):
        await client.post(
            "/events/",
            json={
                "child_id": 1,
                "type": "note",
                "occurred_at": (base + timedelta(minutes=i)).isoformat(),
                "description": f"e{i}",
            },
        )
    await client.post(
        "/events/",
        json={
            "child_id": 2,
            "type": "note",
            "occurred_at": (base + timedelta(minutes=10)).isoformat(),
            "description": "other",
        },
    )

    resp = await client.get("/events/child/1", params={"limit": 2})
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert len(data) == 2
    assert data[0]["occurred_at"] >= data[1]["occurred_at"]
    assert all(item["child_id"] == 1 for item in data)


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_events_for_child_endpoint_returns_empty_list_when_none(client: AsyncClient):
    resp = await client.get("/events/child/12345")
    assert resp.status_code == status.HTTP_200_OK, resp.text
    assert resp.json() == []


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_event_endpoint_happy_path_partial_update(client: AsyncClient):
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc).isoformat()

    resp_create = await client.post(
        "/events/",
        json={
            "child_id": 3,
            "type": "note",
            "occurred_at": ts,
            "description": "Old",
        },
    )
    assert resp_create.status_code == status.HTTP_201_CREATED, resp_create.text
    event_id = resp_create.json()["id"]

    resp = await client.patch(
        f"/events/{event_id}",
        json={"description": "New desc"},
    )
    assert resp.status_code == status.HTTP_200_OK, resp.text
    data = resp.json()

    assert data["id"] == event_id
    assert data["description"] == "New desc"
    assert data["type"] == "note"
    assert data["child_id"] == 3

    returned_dt = datetime.fromisoformat(data["occurred_at"])
    expected_dt = datetime.fromisoformat(ts)

    # maak beide naive voor vergelijking
    returned_naive = returned_dt.replace(tzinfo=None)
    expected_naive = expected_dt.replace(tzinfo=None)

    assert returned_naive == expected_naive


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_event_endpoint_not_found(client: AsyncClient):
    resp = await client.patch("/events/999999", json={"description": "Nope"})
    assert resp.status_code == status.HTTP_404_NOT_FOUND, resp.text
    assert resp.json()["detail"] == "Event not found"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_event_endpoint_happy_path(client: AsyncClient):
    ts = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc).isoformat()

    resp_create = await client.post(
        "/events/",
        json={
            "child_id": 4,
            "type": "note",
            "occurred_at": ts,
        },
    )
    assert resp_create.status_code == status.HTTP_201_CREATED, resp_create.text
    event_id = resp_create.json()["id"]

    resp = await client.delete(f"/events/{event_id}")
    assert resp.status_code == status.HTTP_204_NO_CONTENT, resp.text

    resp_get = await client.get(f"/events/{event_id}")
    assert resp_get.status_code == status.HTTP_404_NOT_FOUND, resp_get.text


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_event_endpoint_not_found(client: AsyncClient):
    resp = await client.delete("/events/999999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND, resp.text
    assert resp.json()["detail"] == "Event not found"
