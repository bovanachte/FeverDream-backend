# tests/integration_tests/test_sensors_endpoints.py

import pytest
import pytest_asyncio
from datetime import date, datetime, timedelta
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
from domains.sensors.models import Sensor
from domains.sensors.router import router as sensors_router
from domains.children.models import Child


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
    app.include_router(sensors_router)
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


async def create_sensor_db(
    session_factory,
    name: str = "Sensor A",
    hardware_id: str = "HW-123",
    placement: str | None = "Torso",
    is_active: bool = True,
    child_id: int | None = None,
) -> Sensor:
    async with session_factory() as session:
        s = Sensor(
            name=name,
            hardware_id=hardware_id,
            placement=placement,
            is_active=is_active,
            child_id=child_id,
        )
        session.add(s)
        await session.commit()
        await session.refresh(s)
        return s


# ---------- POST /sensors/ ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_create_sensor_happy_path(client: AsyncClient, TestSessionLocal):
    child = await create_child(TestSessionLocal)

    payload = {
        "name": "Sensor A",
        "hardware_id": "HW-NEW-1",
        "placement": "Romper torso",
        "is_active": True,
        "child_id": child.id,
    }

    res = await client.post("/sensors/", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["name"] == "Sensor A"
    assert data["hardware_id"] == "HW-NEW-1"
    assert data["placement"] == "Romper torso"
    assert data["is_active"] is True
    assert data["child_id"] == child.id
    assert "id" in data
    assert "date_created" in data
    assert "date_modified" in data


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_sensor_duplicate_hardware_id(client: AsyncClient, TestSessionLocal):
    await create_sensor_db(TestSessionLocal, hardware_id="HW-DUP")

    payload = {
        "name": "Other sensor",
        "hardware_id": "HW-DUP",
        "placement": None,
        "is_active": True,
        "child_id": None,
    }

    res = await client.post("/sensors/", json=payload)
    assert res.status_code == 400
    assert res.json()["detail"] == "Sensor already registered"


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_sensor_validation_error_missing_name(client: AsyncClient):
    payload = {
        "hardware_id": "HW-VAL-1",
        "placement": "Torso",
    }
    res = await client.post("/sensors/", json=payload)
    assert res.status_code == 422


# ---------- GET /sensors/{sensor_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_sensor_happy_path(client: AsyncClient, TestSessionLocal):
    sensor = await create_sensor_db(TestSessionLocal, hardware_id="HW-GET-1")

    res = await client.get(f"/sensors/{sensor.id}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == sensor.id
    assert data["hardware_id"] == "HW-GET-1"


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_sensor_not_found(client: AsyncClient):
    res = await client.get("/sensors/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Sensor not found"


# ---------- GET /sensors/child/{child_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_list_sensors_for_child_happy_path(client: AsyncClient, TestSessionLocal):
    child = await create_child(TestSessionLocal)
    s1 = await create_sensor_db(TestSessionLocal, hardware_id="HW-C1", child_id=child.id)
    s2 = await create_sensor_db(TestSessionLocal, hardware_id="HW-C2", child_id=child.id)
    other_child = await create_child(TestSessionLocal, name="Other")
    await create_sensor_db(TestSessionLocal, hardware_id="HW-OTHER", child_id=other_child.id)

    res = await client.get(f"/sensors/child/{child.id}")
    assert res.status_code == 200
    data = res.json()
    ids = {s["id"] for s in data}
    assert ids == {s1.id, s2.id}


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_sensors_for_child_no_sensors(client: AsyncClient, TestSessionLocal):
    child = await create_child(TestSessionLocal)

    res = await client.get(f"/sensors/child/{child.id}")
    assert res.status_code == 200
    data = res.json()
    assert data == []


# ---------- PATCH /sensors/{sensor_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_update_sensor_happy_path(client: AsyncClient, TestSessionLocal):
    sensor = await create_sensor_db(
        TestSessionLocal,
        name="Old name",
        hardware_id="HW-UPD-1",
        placement="Torso",
        is_active=True,
    )

    payload = {
        "name": "New name",
        "placement": "Arm",
        "is_active": False,
    }

    res = await client.patch(f"/sensors/{sensor.id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "New name"
    assert data["placement"] == "Arm"
    assert data["is_active"] is False
    assert data["hardware_id"] == "HW-UPD-1"
    dt_created = datetime.fromisoformat(data["date_created"])
    dt_modified = datetime.fromisoformat(data["date_modified"])
    assert dt_modified >= dt_created


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_sensor_partial_update(client: AsyncClient, TestSessionLocal):
    sensor = await create_sensor_db(
        TestSessionLocal,
        name="Partial",
        hardware_id="HW-PART-1",
        placement="Torso",
        is_active=True,
    )

    payload = {
        "placement": "Leg",
    }

    res = await client.patch(f"/sensors/{sensor.id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["placement"] == "Leg"
    assert data["name"] == "Partial"
    assert data["is_active"] is True


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_sensor_not_found(client: AsyncClient):
    payload = {"name": "Does not matter"}
    res = await client.patch("/sensors/99999", json=payload)
    assert res.status_code == 404
    assert res.json()["detail"] == "Sensor not found"


# ---------- DELETE /sensors/{sensor_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_sensor_happy_path(client: AsyncClient, TestSessionLocal):
    sensor = await create_sensor_db(TestSessionLocal, hardware_id="HW-DEL-1")

    res = await client.delete(f"/sensors/{sensor.id}")
    assert res.status_code == 204

    res2 = await client.get(f"/sensors/{sensor.id}")
    assert res2.status_code == 404


@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_sensor_not_found(client: AsyncClient):
    res = await client.delete("/sensors/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Sensor not found"
