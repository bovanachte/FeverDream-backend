# tests/sociable_tests/test_children_router.py

import pytest
from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
    async_sessionmaker,
)
from sqlalchemy import select

from db.base_class import Base
from domains.children.models import Child
from domains.parents.models import ParentProfile
from domains.parent_settings.models import ParentSettings
from domains.temperature.models import TemperatureReading  # noqa: F401
from domains.sensors.models import Sensor  # noqa: F401
from domains.events.models import Event  # noqa: F401

from domains.children.router import router as children_router  # pas aan naar jouw pad
from db.session import get_db as real_get_db


@pytest.fixture(scope="module")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
async def async_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine
    await engine.dispose()

@pytest.fixture
async def db(async_engine):
    async_session = async_sessionmaker(
        async_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        yield session
        await session.rollback()

@pytest.fixture
def app(async_engine, db):
    app = FastAPI()
    app.include_router(children_router)

    async def override_get_db():
        yield db

    app.dependency_overrides[real_get_db] = override_get_db
    return app


@pytest.fixture
def client(app):
    return TestClient(app)

async def _create_parent(db: AsyncSession) -> ParentProfile:
    """
    Maak een ParentProfile met alle verplichte velden gevuld.
    Pas dit aan naar de echte ParentProfile definitie.
    """
    # minimale instantie zonder extra kwargs
    parent = ParentProfile()
    # als jouw model verplichte velden heeft (bv. name), zet ze hier:
    if hasattr(ParentProfile, "name"):
        parent.name = "Test Parent"
    if hasattr(ParentProfile, "email"):
        parent.email = "test@example.com"

    db.add(parent)
    await db.commit()
    await db.refresh(parent)
    return parent


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_child_endpoint_creates_child_and_returns_response(app, client, db):
    body = {
        "name": "Alice",
        "date_of_birth": "2020-01-01",
        "medical_history": "None",
        "parent_ids": [],
    }

    resp = client.post("/children", json=body)

    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Alice"
    assert data["date_of_birth"] == "2020-01-01"
    assert data["medical_history"] == "None"
    assert data["code"].startswith("CHILD-")
    assert data.get("parents") in ([], None)

    result = await db.execute(select(Child))
    children = result.scalars().all()
    assert len(children) == 1
    assert children[0].name == "Alice"

@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_child_endpoint_returns_child_when_exists(app, client, db):
    child = Child(
        name="Bob",
        date_of_birth=date(2019, 5, 5),
        medical_history=None,
        code="CHILD-1-BOB",
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)

    resp = client.get(f"/children/{child.id}")

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == child.id
    assert data["name"] == "Bob"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_child_endpoint_returns_404_when_not_found(app, client, db):
    resp = client.get("/children/999999")
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Child not found"

# TODO: (っ °Д °;)っ
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_list_children_for_parent_returns_only_linked_children(app, client, db):
#     parent = await _create_parent(db)
#
#     c1 = Child(
#         name="Eva",
#         date_of_birth=date(2020, 1, 1),
#         medical_history=None,
#         code="CHILD-10-EVA",
#     )
#     c2 = Child(
#         name="Finn",
#         date_of_birth=date(2019, 2, 2),
#         medical_history=None,
#         code="CHILD-11-FIN",
#     )
#     c3 = Child(
#         name="Ghost",
#         date_of_birth=date(2019, 3, 3),
#         medical_history=None,
#         code="CHILD-12-GHO",
#     )
#
#     db.add_all([c1, c2, c3])
#     await db.commit()
#     await db.refresh(c1)
#     await db.refresh(c2)
#     await db.refresh(c3)
#
#     c1.parents.append(parent)
#     c2.parents.append(parent)
#     await db.commit()
#
#     resp = client.get(f"/children/parents/{parent.id}/children")
#
#     assert resp.status_code == 200
#     data = resp.json()
#     names = {c["name"] for c in data}
#     assert names == {"Eva", "Finn"}

@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_child_endpoint_updates_and_returns_child(app, client, db):
    child = Child(
        name="Gina",
        date_of_birth=date(2016, 4, 4),
        medical_history="Old",
        code="CHILD-20-GIN",
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)

    body = {
        "name": "Gina Updated",
        "medical_history": "New history",
    }

    resp = client.patch(f"/children/{child.id}", json=body)

    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "Gina Updated"
    assert data["medical_history"] == "New history"

@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_child_endpoint_returns_404_when_not_found(app, client, db):
    body = {"name": "Nobody"}
    resp = client.patch("/children/999999", json=body)

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Child not found"

@pytest.mark.sociable
@pytest.mark.anyio
async def test_link_child_endpoint_links_parent_and_returns_child(app, client, db):
    parent = await _create_parent(db)
    child = Child(
        name="Henry",
        date_of_birth=date(2015, 5, 5),
        medical_history=None,
        code="CHILD-30-HEN",
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)

    body = {
        "code": child.code,
        "parent_id": parent.id,
    }

    resp = client.post("/children/link", json=body)

    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == child.id
    assert len(data["parents"]) == 1
    assert data["parents"][0]["id"] == parent.id

@pytest.mark.sociable
@pytest.mark.anyio
async def test_link_child_endpoint_returns_404_when_child_not_found(app, client, db):
    body = {"code": "UNKNOWN", "parent_id": 1}
    resp = client.post("/children/link", json=body)

    assert resp.status_code == 404
    assert resp.json()["detail"] == "Child with this code not found"
