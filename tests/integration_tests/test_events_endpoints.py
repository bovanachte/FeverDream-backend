import pytest
import pytest_asyncio
from datetime import datetime, timedelta, date

from fastapi import FastAPI
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    create_async_engine,
    async_sessionmaker,
)

from db.base_class import Base
from db.session import get_db  # pad aanpassen
from domains.children.models import Child
from domains.events.models import Event
from domains.events.router import router as events_router  # pad aanpassen naar jouw router


TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


# ---------- Engine & sessionmaker voor tests ----------

@pytest_asyncio.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="session")
def TestSessionLocal(test_engine):
    return async_sessionmaker(
        test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )


# ---------- FastAPI app + DB override ----------

@pytest_asyncio.fixture
async def app(TestSessionLocal) -> FastAPI:
    app = FastAPI()

    async def override_get_db():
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
    app.include_router(events_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


# ---------- Data fixture: child ----------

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


# ---------- POST /events/ ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_create_event_happy_path(client: AsyncClient, child: Child):
    payload = {
        "child_id": child.id,
        "type": "medication",
        "occurred_at": datetime.utcnow().isoformat(),
        "description": "Paracetamol",
        "temperature": 38.5,
        "medication_name": "Paracetamol",
        "medication_dose": "5ml",
        "seizure_duration_sec": None,
    }

    res = await client.post("/events/", json=payload)
    assert res.status_code == 201
    data = res.json()

    assert data["child_id"] == child.id
    assert data["type"] == "medication"
    assert data["description"] == "Paracetamol"
    assert data["medication_name"] == "Paracetamol"
    assert data["medication_dose"] == "5ml"
    assert "id" in data
    assert "date_created" in data
    assert "date_modified" in data


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_event_validation_error(client: AsyncClient, child: Child):
    # type ontbreekt → schema-validatiefout
    payload = {
        "child_id": child.id,
        "occurred_at": datetime.utcnow().isoformat(),
    }
    res = await client.post("/events/", json=payload)
    assert res.status_code == 422


# ---------- GET /events/{event_id} ----------

@pytest_asyncio.fixture
async def event(TestSessionLocal, child: Child) -> Event:
    async with TestSessionLocal() as session:
        e = Event(
            child_id=child.id,
            type="note",
            description="Initial note",
            occurred_at=datetime.utcnow(),
        )
        session.add(e)
        await session.commit()
        await session.refresh(e)
        return e


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_event_happy_path(client: AsyncClient, event: Event):
    res = await client.get(f"/events/{event.id}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == event.id
    assert data["child_id"] == event.child_id
    assert data["type"] == event.type
    assert data["description"] == event.description


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_event_not_found(client: AsyncClient):
    res = await client.get("/events/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Event not found"


# ---------- GET /events/child/{child_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_list_events_for_child_ordering_and_limit(
    client: AsyncClient, TestSessionLocal, child: Child
):
    async with TestSessionLocal() as session:
        now = datetime.utcnow()
        e1 = Event(
            child_id=child.id,
            type="note",
            description="Old",
            occurred_at=now - timedelta(hours=2),
        )
        e2 = Event(
            child_id=child.id,
            type="note",
            description="New",
            occurred_at=now - timedelta(hours=1),
        )
        e3 = Event(
            child_id=child.id,
            type="note",
            description="Newest",
            occurred_at=now,
        )
        session.add_all([e1, e2, e3])
        await session.commit()

    # limit 2, sorted desc by occurred_at → we verwachten "Newest", "New"
    res = await client.get(f"/events/child/{child.id}?limit=2")
    assert res.status_code == 200
    data = res.json()
    assert len(data) == 2
    assert data[0]["description"] == "Newest"
    assert data[1]["description"] == "New"


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_events_for_child_empty_list(
    client: AsyncClient, child: Child
):
    res = await client.get(f"/events/child/{child.id}")
    assert res.status_code == 200
    assert res.json() == []


# ---------- PATCH /events/{event_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_update_event_happy_path(client: AsyncClient, event: Event):
    payload = {
        "description": "Updated note",
        "temperature": 37.5,
    }
    res = await client.patch(f"/events/{event.id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == event.id
    assert data["description"] == "Updated note"
    assert data["temperature"] == 37.5


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_event_partial_update_keeps_other_fields(
    client: AsyncClient, event: Event
):
    old_type = event.type
    payload = {
        "description": "Only description changed",
    }
    res = await client.patch(f"/events/{event.id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["description"] == "Only description changed"
    assert data["type"] == old_type


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_event_not_found(client: AsyncClient):
    res = await client.patch("/events/99999", json={"description": "X"})
    assert res.status_code == 404
    assert res.json()["detail"] == "Event not found"


# ---------- DELETE /events/{event_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_event_happy_path(client: AsyncClient, event: Event):
    res = await client.delete(f"/events/{event.id}")
    assert res.status_code == 204

    # daarna mag hij niet meer bestaan
    res2 = await client.get(f"/events/{event.id}")
    assert res2.status_code == 404


@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_event_not_found(client: AsyncClient):
    res = await client.delete("/events/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Event not found"
