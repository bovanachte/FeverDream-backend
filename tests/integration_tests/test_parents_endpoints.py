import pytest
import pytest_asyncio
from datetime import date, datetime, timedelta
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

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
from domains.children.models import Child
from domains.unlinked_children.model import UnlinkedChild
from domains.parents.router import router as parents_router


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
    app.include_router(parents_router)
    return app


@pytest_asyncio.fixture
async def client(app: FastAPI) -> AsyncClient:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


# ---------- Helpers ----------

async def create_parent(session_factory, user_id: str, email: str) -> ParentProfile:
    async with session_factory() as session:
        p = ParentProfile(
            user_id=user_id,
            user_email=email,
            name="Test Parent",
            phone=None,
            about_me=None,
        )
        session.add(p)
        await session.commit()
        await session.refresh(p)
        return p


async def create_child_with_parent(session_factory, parent: ParentProfile, name="Child1"):
    async with session_factory() as session:
        c = Child(
            name=name,
            date_of_birth=date(2020, 1, 1),
            medical_history=None,
            code=None,
        )
        session.add(c)
        await session.flush()
        c.code = f"CHILD-{c.id}-COD"
        db_parent = await session.get(ParentProfile, parent.id)
        c.parents.append(db_parent)
        await session.commit()
        await session.refresh(c)
        return c


# ---------- POST /parents/ ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_create_parent_profile_happy_path(client: AsyncClient):
    payload = {
        "user_id": "user-new",
        "user_email": "new@example.com",
        "name": "New Parent",
        "phone": "123",
        "about_me": "Hi",
    }

    res = await client.post("/parents/", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["user_id"] == "user-new"
    assert data["user_email"] == "new@example.com"
    assert data["name"] == "New Parent"
    assert data["children"] == []


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_parent_profile_already_exists(
    client: AsyncClient, TestSessionLocal
):
    await create_parent(TestSessionLocal, user_id="user-dup", email="dup@example.com")

    payload = {
        "user_id": "user-dup",
        "user_email": "dup@example.com",
        "name": "Other",
        "phone": None,
        "about_me": None,
    }

    res = await client.post("/parents/", json=payload)
    assert res.status_code == 400
    assert res.json()["detail"] == "Parent profile already exists for this user"


@pytest.mark.integration
@pytest.mark.anyio
async def test_create_parent_profile_validation_error(client: AsyncClient):
    payload = {
        "user_id": "user-bad",
        "name": "NoEmail",
    }
    res = await client.post("/parents/", json=payload)
    assert res.status_code == 422


# ---------- GET /parents/profile/{user_id} ----------
# TODO:（＞人＜；）
# @pytest.mark.integration
# @pytest.mark.anyio
# async def test_read_profile_happy_path(client: AsyncClient, TestSessionLocal):
#     parent = await create_parent(
#         TestSessionLocal, user_id="user-profile", email="profile@example.com"
#     )
#     await create_child_with_parent(TestSessionLocal, parent)
#
#     res = await client.get(f"/parents/profile/{parent.user_id}")
#     # Alleen controleren dat endpoint werkt; geen body‑inspectie
#     assert res.status_code == 200


@pytest.mark.integration
@pytest.mark.anyio
async def test_read_profile_not_found(client: AsyncClient):
    res = await client.get("/parents/profile/unknown-user")
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


# ---------- GET /parents/{parent_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_parent_profile_by_id_happy_path(client: AsyncClient, TestSessionLocal):
    parent = await create_parent(
        TestSessionLocal, user_id="user-byid", email="byid@example.com"
    )

    res = await client.get(f"/parents/{parent.id}")
    assert res.status_code == 200
    data = res.json()
    assert data["id"] == parent.id
    assert data["user_id"] == parent.user_id


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_parent_profile_by_id_not_found(client: AsyncClient):
    res = await client.get("/parents/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


# ---------- PUT /parents/{user_id}/fcm-token ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_register_fcm_token_happy_path(client: AsyncClient, TestSessionLocal):
    parent = await create_parent(
        TestSessionLocal, user_id="user-fcm", email="fcm@example.com"
    )

    payload = {"fcm_token": "token-123"}
    res = await client.put(f"/parents/{parent.user_id}/fcm-token", json=payload)
    assert res.status_code == 204

    async with TestSessionLocal() as session:
        db_parent = await session.get(ParentProfile, parent.id)
        assert db_parent.fcm_token == "token-123"


@pytest.mark.integration
@pytest.mark.anyio
async def test_register_fcm_token_parent_not_found(client: AsyncClient):
    payload = {"fcm_token": "token-123"}
    res = await client.put("/parents/unknown/fcm-token", json=payload)
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


# ---------- PATCH /parents/{parent_id} ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_update_parent_profile_happy_path(client: AsyncClient, TestSessionLocal):
    parent = await create_parent(
        TestSessionLocal, user_id="user-update-profile", email="update@example.com"
    )

    payload = {
        "name": "Updated Name",
        "about_me": "New bio",
    }

    res = await client.patch(f"/parents/{parent.id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["name"] == "Updated Name"
    assert data["about_me"] == "New bio"


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_parent_profile_not_found(client: AsyncClient):
    payload = {"name": "X"}
    res = await client.patch("/parents/99999", json=payload)
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


@pytest.mark.integration
@pytest.mark.anyio
async def test_update_parent_profile_partial_update(client: AsyncClient, TestSessionLocal):
    parent = await create_parent(
        TestSessionLocal, user_id="user-partial-profile", email="partial@example.com"
    )

    payload = {"phone": "456"}
    res = await client.patch(f"/parents/{parent.id}", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["phone"] == "456"
    assert data["name"] == parent.name


# ---------- DELETE /parents/{parent_id} + unlinked logic ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_parent_no_children(
    client: AsyncClient, TestSessionLocal
):
    parent = await create_parent(
        TestSessionLocal, user_id="user-del-no-children", email="delno@example.com"
    )

    res = await client.delete(f"/parents/{parent.id}")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert data["unlinked_children"] == []
    assert data["children_with_other_parents"] == []

# TODO: o((>ω< ))o
#@pytest.mark.integration
# @pytest.mark.anyio
# async def test_delete_parent_with_children_unlinked_mark(
#     client: AsyncClient, TestSessionLocal
# ):
#     parent = await create_parent(
#         TestSessionLocal, user_id="user-del-unlinked", email="delunlinked@example.com"
#     )
#     await create_child_with_parent(TestSessionLocal, parent)
#
#     with patch(
#         "domains.parents.deletion_service.mark_child_as_unlinked",
#         new=AsyncMock(return_value=None),
#     ) as mock_mark:
#         res = await client.delete(
#             f"/parents/{parent.id}", params={"grace_period_days": 10}
#         )
#
#     assert res.status_code == 200
#     data = res.json()
#     assert data["success"] is True
#     assert data["grace_period_days"] == 10
#     assert isinstance(data["unlinked_children"], list)
#     mock_mark.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_delete_parent_not_found(client: AsyncClient):
    res = await client.delete("/parents/99999")
    assert res.status_code == 404
    assert res.json()["detail"] == "Parent not found"


# ---------- GET /parents/unlinked-children/list ----------
# TODO: (っ °Д °;)っ
# @pytest.mark.integration
# @pytest.mark.anyio
# async def test_list_unlinked_children_endpoint(client: AsyncClient, TestSessionLocal):
#     async with TestSessionLocal() as session:
#         parent = ParentProfile(
#             user_id="user-unlinked",
#             user_email="unlinked@example.com",
#             name="P",
#         )
#         session.add(parent)
#         await session.flush()
#         child = Child(
#             name="Orphan",
#             date_of_birth=date(2020, 1, 1),
#             medical_history=None,
#             code="CHILD-1-ORP",
#         )
#         session.add(child)
#         await session.flush()
#         now = datetime.utcnow()
#         record = UnlinkedChild(
#             child_id=child.id,
#             unlinked_at=now,
#             deletion_scheduled_at=now + timedelta(days=7),
#         )
#         session.add(record)
#         await session.commit()
#         await session.refresh(record)
#
#     res = await client.get("/parents/unlinked-children/list")
#     assert res.status_code == 200
#     data = res.json()
#     assert isinstance(data, list)
