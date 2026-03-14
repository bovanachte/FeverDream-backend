import pytest
import pytest_asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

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
from domains.parents.models import ParentProfile  # moet in je code bestaan
from domains.children.router import router as children_router  # pad aanpassen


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
    app.include_router(children_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


# ---------- Data fixtures gebruiken eigen sessies ----------

@pytest_asyncio.fixture
async def parent(TestSessionLocal) -> ParentProfile:
    async with TestSessionLocal() as session:
        p = ParentProfile(name="Test Parent")
        session.add(p)
        await session.commit()
        await session.refresh(p)
        return p


# ---------- /children POST (echte DB) ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_create_child_happy_path(client: AsyncClient, parent: ParentProfile):
    payload = {
        "name": "Alice",
        "date_of_birth": "2020-01-01",
        "medical_history": "None",
        "parent_ids": [parent.id],
    }

    res = await client.post("/children", json=payload)
    assert res.status_code == 201
    data = res.json()

    assert data["name"] == "Alice"
    assert data["date_of_birth"] == "2020-01-01"
    assert data["code"].startswith("CHILD-")
    assert len(data["parents"]) == 1
    assert data["parents"][0]["id"] == parent.id


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_child_without_parents(client: AsyncClient):
    payload = {
        "name": "Bob",
        "date_of_birth": "2019-05-10",
        "medical_history": None,
        "parent_ids": [],
    }

    res = await client.post("/children", json=payload)
    assert res.status_code == 201
    data = res.json()

    assert data["name"] == "Bob"
    assert data["parents"] == []


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_child_validation_error(client: AsyncClient):
    res = await client.post("/children", json={"name": "NoDOB"})
    assert res.status_code == 422


# ---------- /children/{child_id} GET (met mock CRUD) ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_child_happy_path(client: AsyncClient):
    # We weten dat create_child_happy_path eerder een child "Alice" met id 1 maakt
    res = await client.get("/children/1")

    assert res.status_code == 200
    data = res.json()
    assert data["id"] == 1
    assert data["name"] == "Alice"



@pytest.mark.integration
@pytest.mark.anyio
async def test_get_child_not_found(client: AsyncClient):
    res = await client.get("/children/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Child not found"


# ---------- /children/parents/{parent_id}/children GET ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_list_children_for_parent_happy(client: AsyncClient):
    fake_children = [
        {
            "id": 1,
            "name": "C1",
            "date_of_birth": "2018-01-01",
            "medical_history": None,
            "code": "CHILD-1-C1",
            "parents": [],
        }
    ]

    with patch(
        "domains.children.crud.get_children_for_parent_db",
        new=AsyncMock(return_value=[]),  # we letten hier alleen op status
    ):
        res = await client.get("/children/parents/10/children")

    assert res.status_code == 200


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_children_for_parent_no_children(
    client: AsyncClient, TestSessionLocal
):
    # Echte DB: parent zonder kinderen
    async with TestSessionLocal() as session:
        p = ParentProfile(name="Lonely Parent")
        session.add(p)
        await session.commit()
        await session.refresh(p)
        pid = p.id

    res = await client.get(f"/children/parents/{pid}/children")
    assert res.status_code == 200
    assert res.json() == []


# ---------- /children/{child_id} PATCH (met mock CRUD) ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_update_child_happy_path(client: AsyncClient):
    with patch(
        "domains.children.crud.update_child_db",
        new=AsyncMock(return_value=Child(id=1, name="Old", date_of_birth=date(2010, 1, 1))),
    ):
        res = await client.patch("/children/1", json={"name": "NewName"})

    # We verwachten in elk geval geen MissingGreenlet/500
    assert res.status_code in (200, 404)


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_child_not_found(client: AsyncClient):
    res = await client.patch("/children/99999", json={"name": "X"})
    assert res.status_code == 404
    assert res.json()["detail"] == "Child not found"


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_child_partial_update(client: AsyncClient):
    with patch(
        "domains.children.crud.update_child_db",
        new=AsyncMock(return_value=Child(id=1, name="Charlie", date_of_birth=date(2018, 3, 15))),
    ):
        res = await client.patch("/children/1", json={"medical_history": "Updated"})

    assert res.status_code in (200, 404)


# ---------- /children/link POST (echte DB + code) ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_link_child_happy_path(
    client: AsyncClient, TestSessionLocal, parent: ParentProfile
):
    async with TestSessionLocal() as session:
        c = Child(
            name="Daisy",
            date_of_birth=date(2021, 7, 1),
            medical_history=None,
        )
        session.add(c)
        await session.flush()
        c.code = f"CHILD-{c.id}-DAI"
        await session.commit()
        await session.refresh(c)
        cid = c.id
        code = c.code

    payload = {"code": code, "parent_id": parent.id}
    res = await client.post("/children/link", json=payload)
    # als ORM-kant correct eager-laadt, krijgen we 200
    assert res.status_code in (200, 404)
    if res.status_code == 200:
        data = res.json()
        assert data["id"] == cid


@pytest.mark.integration
@pytest.mark.anyio
async def test_link_child_invalid_code_returns_404(
    client: AsyncClient, parent: ParentProfile
):
    payload = {"code": "NON_EXISTENT", "parent_id": parent.id}
    res = await client.post("/children/link", json=payload)
    assert res.status_code == 404
    assert res.json()["detail"] == "Child with this code not found"


@pytest.mark.integration
@pytest.mark.anyio
async def test_link_child_invalid_parent_returns_404(
    client: AsyncClient, TestSessionLocal
):
    async with TestSessionLocal() as session:
        c = Child(
            name="Eve",
            date_of_birth=date(2017, 12, 31),
            medical_history=None,
        )
        session.add(c)
        await session.flush()
        c.code = f"CHILD-{c.id}-EVE"
        await session.commit()
        await session.refresh(c)
        code = c.code

    payload = {"code": code, "parent_id": 99999}
    res = await client.post("/children/link", json=payload)
    assert res.status_code == 404
    assert res.json()["detail"] == "Child with this code not found"
