# tests/sociable_tests/test_sensors_full.py

import pytest
from typing import AsyncGenerator, Optional
from datetime import datetime, timezone, date as date_cls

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

from domains.sensors.models import Sensor
from domains.sensors.router import router as sensors_router
import domains.sensors.crud as sensors_crud
from domains.sensors.schemas import SensorCreate, SensorUpdate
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
    app.include_router(sensors_router)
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

_child_counter = 0  # voor unieke codes/namen


async def create_child(
    db: AsyncSession,
    name: str = "Test Child",
    code: Optional[str] = None,
) -> Child:
    global _child_counter
    _child_counter += 1
    if code is None:
        code = f"TEST-CODE-{_child_counter}"

    child = Child(
        name=f"{name}-{_child_counter}",
        code=code,
        date_of_birth=date_cls(2020, 1, 1),
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)
    return child


# ---------- CRUD: create_sensor / get_sensor / get_sensor_by_hardware_id / get_sensors_for_child ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_sensor_creates_record(db: AsyncSession):
    child = await create_child(db)
    sensor_in = SensorCreate(
        name="Sensor A",
        hardware_id="HW-001",
        placement="Torso",
        is_active=True,
        child_id=child.id,
    )

    sensor = await sensors_crud.create_sensor(db, sensor_in)

    assert sensor.id is not None
    assert sensor.name == "Sensor A"
    assert sensor.hardware_id == "HW-001"
    assert sensor.child_id == child.id
    assert sensor.is_active is True


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensor_returns_existing(db: AsyncSession):
    sensor_in = SensorCreate(
        name="Sensor B",
        hardware_id="HW-002",
        placement=None,
        is_active=True,
        child_id=None,
    )
    created = await sensors_crud.create_sensor(db, sensor_in)

    fetched = await sensors_crud.get_sensor(db, created.id)

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.hardware_id == "HW-002"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensor_returns_none_when_missing(db: AsyncSession):
    result = await sensors_crud.get_sensor(db, sensor_id=9999)
    assert result is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensor_by_hardware_id_returns_sensor(db: AsyncSession):
    sensor_in = SensorCreate(
        name="Sensor C",
        hardware_id="HW-003",
        placement="Leg",
        is_active=False,
        child_id=None,
    )
    created = await sensors_crud.create_sensor(db, sensor_in)

    fetched = await sensors_crud.get_sensor_by_hardware_id(db, "HW-003")

    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.name == "Sensor C"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensor_by_hardware_id_returns_none_for_unknown(db: AsyncSession):
    result = await sensors_crud.get_sensor_by_hardware_id(db, "UNKNOWN-HW")
    assert result is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensors_for_child_returns_all_for_child(db: AsyncSession):
    child1 = await create_child(db, name="Child1")
    child2 = await create_child(db, name="Child2")

    s1 = await sensors_crud.create_sensor(
        db,
        SensorCreate(
            name="S1",
            hardware_id="HW-C1-1",
            placement=None,
            is_active=True,
            child_id=child1.id,
        ),
    )
    s2 = await sensors_crud.create_sensor(
        db,
        SensorCreate(
            name="S2",
            hardware_id="HW-C1-2",
            placement=None,
            is_active=True,
            child_id=child1.id,
        ),
    )
    await sensors_crud.create_sensor(
        db,
        SensorCreate(
            name="S3",
            hardware_id="HW-C2-1",
            placement=None,
            is_active=True,
            child_id=child2.id,
        ),
    )

    sensors_child1 = await sensors_crud.get_sensors_for_child(db, child1.id)
    ids = {s.id for s in sensors_child1}
    assert ids == {s1.id, s2.id}

    sensors_child2 = await sensors_crud.get_sensors_for_child(db, child2.id)
    assert len(sensors_child2) == 1
    assert sensors_child2[0].hardware_id == "HW-C2-1"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensors_for_child_returns_empty_when_none(db: AsyncSession):
    child = await create_child(db, name="NoSensors")
    sensors = await sensors_crud.get_sensors_for_child(db, child.id)
    assert sensors == []


# ---------- CRUD: update_sensor / delete_sensor ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_sensor_updates_only_given_fields(db: AsyncSession):
    child = await create_child(db)
    sensor = await sensors_crud.create_sensor(
        db,
        SensorCreate(
            name="Old Name",
            hardware_id="HW-UPD-1",
            placement="Arm",
            is_active=True,
            child_id=child.id,
        ),
    )

    sensor_in = SensorUpdate(
        name="New Name",
        placement="Torso",
        is_active=False,
    )

    updated = await sensors_crud.update_sensor(db, sensor.id, sensor_in)

    assert updated is not None
    assert updated.id == sensor.id
    assert updated.name == "New Name"
    assert updated.placement == "Torso"
    assert updated.is_active is False
    assert updated.child_id == child.id


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_sensor_can_unassign_child(db: AsyncSession):
    child = await create_child(db)
    sensor = await sensors_crud.create_sensor(
        db,
        SensorCreate(
            name="With Child",
            hardware_id="HW-UPD-2",
            placement=None,
            is_active=True,
            child_id=child.id,
        ),
    )

    updated = await sensors_crud.update_sensor(
        db,
        sensor.id,
        SensorUpdate(child_id=None),
    )

    assert updated is not None
    assert updated.child_id is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_sensor_returns_none_when_not_found(db: AsyncSession):
    result = await sensors_crud.update_sensor(
        db,
        sensor_id=9999,
        sensor_in=SensorUpdate(name="Does not exist"),
    )
    assert result is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_sensor_deletes_and_returns_true(db: AsyncSession):
    sensor = await sensors_crud.create_sensor(
        db,
        SensorCreate(
            name="Del Me",
            hardware_id="HW-DEL-1",
            placement=None,
            is_active=True,
            child_id=None,
        ),
    )

    ok = await sensors_crud.delete_sensor(db, sensor.id)
    assert ok is True

    res = await db.execute(select(Sensor).where(Sensor.id == sensor.id))
    assert res.scalar_one_or_none() is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_sensor_returns_false_when_not_found(db: AsyncSession):
    ok = await sensors_crud.delete_sensor(db, sensor_id=9999)
    assert ok is False


# ---------- Router: POST /sensors/ ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_sensor_endpoint_happy_path(client: AsyncClient, db: AsyncSession):
    child = await create_child(db)

    payload = {
        "name": "API Sensor",
        "hardware_id": "HW-API-1",
        "placement": "Torso",
        "is_active": True,
        "child_id": child.id,
    }

    resp = await client.post("/sensors/", json=payload)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    data = resp.json()

    assert data["name"] == "API Sensor"
    assert data["hardware_id"] == "HW-API-1"
    assert data["child_id"] == child.id
    assert "id" in data
    assert "date_created" in data
    assert "date_modified" in data


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_sensor_endpoint_conflict_on_duplicate_hardware_id(
    client: AsyncClient,
):
    payload = {
        "name": "First",
        "hardware_id": "HW-DUP-1",
        "placement": None,
        "is_active": True,
        "child_id": None,
    }
    resp1 = await client.post("/sensors/", json=payload)
    assert resp1.status_code == status.HTTP_201_CREATED

    payload_dup = {
        "name": "Second",
        "hardware_id": "HW-DUP-1",
        "placement": "Leg",
        "is_active": True,
        "child_id": None,
    }
    resp2 = await client.post("/sensors/", json=payload_dup)
    assert resp2.status_code == status.HTTP_400_BAD_REQUEST
    assert resp2.json()["detail"] == "Sensor already registered"


# ---------- Router: GET /sensors/{sensor_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensor_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        sensor = await sensors_crud.create_sensor(
            session,
            SensorCreate(
                name="Get Me",
                hardware_id="HW-GET-1",
                placement=None,
                is_active=True,
                child_id=None,
            ),
        )

    resp = await client.get(f"/sensors/{sensor.id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["id"] == sensor.id
    assert data["hardware_id"] == "HW-GET-1"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_sensor_endpoint_not_found(client: AsyncClient):
    resp = await client.get("/sensors/99999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Sensor not found"


# ---------- Router: GET /sensors/child/{child_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_sensors_for_child_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        child = await create_child(session, name="Child L")
        await sensors_crud.create_sensor(
            session,
            SensorCreate(
                name="S-A",
                hardware_id="HW-L-1",
                placement=None,
                is_active=True,
                child_id=child.id,
            ),
        )
        await sensors_crud.create_sensor(
            session,
            SensorCreate(
                name="S-B",
                hardware_id="HW-L-2",
                placement=None,
                is_active=False,
                child_id=child.id,
            ),
        )

    resp = await client.get(f"/sensors/child/{child.id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    names = {s["name"] for s in data}
    assert names == {"S-A", "S-B"}


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_sensors_for_child_endpoint_returns_empty_list(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        child = await create_child(session, name="Child Empty")

    resp = await client.get(f"/sensors/child/{child.id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data == []


# ---------- Router: PATCH /sensors/{sensor_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_sensor_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        sensor = await sensors_crud.create_sensor(
            session,
            SensorCreate(
                name="Old",
                hardware_id="HW-UPD-API-1",
                placement="Arm",
                is_active=True,
                child_id=None,
            ),
        )

    payload = {
        "name": "New API Name",
        "placement": "Torso",
        "is_active": False,
    }

    resp = await client.patch(f"/sensors/{sensor.id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["id"] == sensor.id
    assert data["name"] == "New API Name"
    assert data["placement"] == "Torso"
    assert data["is_active"] is False


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_sensor_endpoint_not_found(client: AsyncClient):
    payload = {"name": "Does not matter"}
    resp = await client.patch("/sensors/99999", json=payload)
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Sensor not found"


# ---------- Router: DELETE /sensors/{sensor_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_sensor_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        sensor = await sensors_crud.create_sensor(
            session,
            SensorCreate(
                name="To delete",
                hardware_id="HW-DEL-API-1",
                placement=None,
                is_active=True,
                child_id=None,
            ),
        )

    resp = await client.delete(f"/sensors/{sensor.id}")
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    async with AsyncSessionLocal() as session:
        res = await session.execute(select(Sensor).where(Sensor.id == sensor.id))
        assert res.scalar_one_or_none() is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_sensor_endpoint_not_found(client: AsyncClient):
    resp = await client.delete("/sensors/99999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Sensor not found"
