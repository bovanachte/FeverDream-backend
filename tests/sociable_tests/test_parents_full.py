# tests/sociable_tests/test_parents_full.py

import pytest
from typing import AsyncGenerator, Optional
from datetime import datetime, timedelta, timezone, date as date_cls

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

from domains.parents.models import ParentProfile
from domains.parents.router import router as parents_router
import domains.parents.crud as parents_crud
from domains.parents.deletion_service import (
    delete_parent_and_handle_children,
    check_and_restore_unlinked_children,
)
from domains.children.models import Child
from domains.unlinked_children.model import UnlinkedChild
from domains.parents.schemas import ParentProfileCreate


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
    app.include_router(parents_router)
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

async def create_parent(
    db: AsyncSession,
    user_id: str,
    email: Optional[str] = None,
    name: str = "Parent Name",
) -> ParentProfile:
    if email is None:
        email = f"{user_id}@example.com"
    payload = ParentProfileCreate(
        user_id=user_id,
        user_email=email,
        name=name,
        phone=None,
        about_me=None,
    )
    profile = await parents_crud.create_parent_profile(db, payload)
    return profile


async def create_child(
    db: AsyncSession,
    name: str,
    code: str,
) -> Child:
    child = Child(
        name=name,
        code=code,
        date_of_birth=date_cls(2020, 1, 1),
    )
    db.add(child)
    await db.commit()
    await db.refresh(child)
    return child


async def link_child_parent(
    db: AsyncSession,
    child: Child,
    parent: ParentProfile,
):
    parent.children.append(child)
    await db.commit()
    await db.refresh(parent)
    await db.refresh(child)


# ---------- CRUD: create_parent_profile / get_parent_profile_by_userid ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_parent_profile_creates_and_loads_children(db: AsyncSession):
    payload = ParentProfileCreate(
        user_id="user-1",
        user_email="user1@example.com",
        name="Parent One",
        phone="123",
        about_me="About",
    )

    profile = await parents_crud.create_parent_profile(db, payload)

    assert profile.id is not None
    assert profile.user_id == "user-1"
    assert profile.user_email == "user1@example.com"
    assert profile.children == []


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_parent_profile_by_userid_returns_profile(db: AsyncSession):
    parent = await create_parent(db, user_id="user-2")

    fetched = await parents_crud.get_parent_profile_by_userid(db, "user-2")

    assert fetched is not None
    assert fetched.id == parent.id
    assert fetched.user_email == f"user-2@example.com"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_parent_profile_by_userid_returns_none_for_unknown(db: AsyncSession):
    result = await parents_crud.get_parent_profile_by_userid(db, "does-not-exist")
    assert result is None


# ---------- deletion_service: delete_parent_and_handle_children ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_parent_and_handle_children_parent_not_found(db: AsyncSession):
    res = await delete_parent_and_handle_children(db, parent_id=999)
    assert res["success"] is False
    assert res["message"] == "Parent not found"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_parent_and_handle_children_children_become_unlinked(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    parent = await create_parent(db, user_id="user-3")
    child = await create_child(db, name="Child Solo", code="C1")
    await link_child_parent(db, child, parent)

    called = {"marked": []}

    async def fake_mark_child(db_arg, child_id: int, grace: int):
        called["marked"].append((child_id, grace))

    monkeypatch.setattr("domains.parents.deletion_service.mark_child_as_unlinked", fake_mark_child)

    res = await delete_parent_and_handle_children(
        db, parent_id=parent.id, grace_period_days=10
    )

    assert res["success"] is True
    assert res["parent_id"] == parent.id
    assert res["grace_period_days"] == 10
    assert len(res["unlinked_children"]) == 1
    assert res["unlinked_children"][0]["id"] == child.id
    assert called["marked"] == [(child.id, 10)]

    p = await db.get(ParentProfile, parent.id)
    assert p is None


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_parent_and_handle_children_children_with_other_parents(
    db: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    parent1 = await create_parent(db, user_id="user-4-a")
    parent2 = await create_parent(db, user_id="user-4-b")
    child = await create_child(db, name="Child Shared", code="CSH")
    await link_child_parent(db, child, parent1)
    await link_child_parent(db, child, parent2)

    called = {"marked": []}

    async def fake_mark_child(db_arg, child_id: int, grace: int):
        called["marked"].append(child_id)

    monkeypatch.setattr("domains.parents.deletion_service.mark_child_as_unlinked", fake_mark_child)

    res = await delete_parent_and_handle_children(
        db, parent_id=parent1.id, grace_period_days=14
    )

    assert res["success"] is True
    assert res["unlinked_children"] == []
    assert len(res["children_with_other_parents"]) == 1
    assert res["children_with_other_parents"][0]["id"] == child.id
    assert res["children_with_other_parents"][0]["remaining_parents"] == 1
    assert called["marked"] == []

    remaining_parent = await db.get(ParentProfile, parent2.id)
    assert remaining_parent is not None

# TODO: ＼（〇_ｏ）／
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_delete_parent_and_handle_children_mixed_children(
#     db: AsyncSession,
#     monkeypatch: pytest.MonkeyPatch,
# ):
#     parent = await create_parent(db, user_id="user-5")
#     other_parent = await create_parent(db, user_id="user-5-b")
#
#     child_only = await create_child(db, name="Only", code="O1")
#     child_shared = await create_child(db, name="Shared", code="S1")
#
#     await link_child_parent(db, child_only, parent)
#     await link_child_parent(db, child_shared, parent)
#     await link_child_parent(db, child_shared, other_parent)
#
#     marked_ids: list[int] = []
#
#     async def fake_mark_child(db_arg, child_id: int, grace: int):
#         marked_ids.append(child_id)
#
#     monkeypatch.setattr("domains.parents.deletion_service.mark_child_as_unlinked", fake_mark_child)
#
#     res = await delete_parent_and_handle_children(
#         db, parent_id=parent.id, grace_period_days=7
#     )
#
#     assert res["success"] is True
#     assert {c["id"] for c in res["unlinked_children"]} == {child_only.id}
#     assert {c["id"] for c in res["children_with_other_parents"]} == {child_shared.id}
#     assert marked_ids == [child_only.id]


# ---------- deletion_service: check_and_restore_unlinked_children ----------

# TODO: (*￣3￣)╭
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_check_and_restore_unlinked_children_restores_children_with_parents(
#     db: AsyncSession,
#     monkeypatch: pytest.MonkeyPatch,
# ):
#     child = await create_child(db, name="Restored Child", code="R1")
#     parent = await create_parent(db, user_id="user-6")
#     await link_child_parent(db, child, parent)
#
#     class DummyUnlinked:
#         def __init__(self, child_id: int):
#             self.child_id = child_id
#
#     dummy_record = DummyUnlinked(child_id=child.id)
#
#     async def fake_get_all(db_arg):
#         return [dummy_record]
#
#     removed_ids: list[int] = []
#
#     async def fake_remove(db_arg, child_id: int):
#         removed_ids.append(child_id)
#
#     monkeypatch.setattr(
#         "domains.parents.deletion_service.get_all_unlinked_children", fake_get_all
#     )
#     monkeypatch.setattr(
#         "domains.parents.deletion_service.remove_unlinked_status", fake_remove
#     )
#
#     restored_ids = await check_and_restore_unlinked_children(db)
#
#     assert restored_ids == [child.id]
#    assert removed_ids == [child.id]

# TODO: ψ(._. )>
# @pytest.mark.sociable
# @pytest.mark.anyio
# async def test_check_and_restore_unlinked_children_skips_children_without_parents(
#     db: AsyncSession,
#     monkeypatch: pytest.MonkeyPatch,
# ):
#     child = await create_child(db, name="Still Unlinked", code="R2")
#
#     class DummyUnlinked:
#         def __init__(self, child_id: int):
#             self.child_id = child_id
#
#     dummy_record = DummyUnlinked(child_id=child.id)
#
#     async def fake_get_all(db_arg):
#         return [dummy_record]
#
#     async def fake_remove(db_arg, child_id: int):
#         raise AssertionError("remove_unlinked_status should not be called")
#
#     monkeypatch.setattr(
#         "domains.parents.deletion_service.get_all_unlinked_children", fake_get_all
#     )
#     monkeypatch.setattr(
#         "domains.parents.deletion_service.remove_unlinked_status", fake_remove
#     )
#
#     restored_ids = await check_and_restore_unlinked_children(db)
#
#     assert restored_ids == []


# ---------- Router: POST /parents/ ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_parent_profile_endpoint_happy_path(client: AsyncClient):
    payload = {
        "user_id": "user-api-1",
        "user_email": "api1@example.com",
        "name": "API Parent",
        "phone": "123",
        "about_me": "Hello",
    }

    resp = await client.post("/parents/", json=payload)
    assert resp.status_code == status.HTTP_201_CREATED, resp.text
    data = resp.json()

    assert data["user_id"] == "user-api-1"
    assert data["user_email"] == "api1@example.com"
    assert data["name"] == "API Parent"
    assert data["children"] == []


@pytest.mark.sociable
@pytest.mark.anyio
async def test_create_parent_profile_endpoint_conflict_for_existing_user(
    client: AsyncClient,
):
    payload = {
        "user_id": "user-api-2",
        "user_email": "existing@example.com",
        "name": "Existing",
    }
    resp1 = await client.post("/parents/", json=payload)
    assert resp1.status_code == status.HTTP_201_CREATED

    payload_dup = {
        "user_id": "user-api-2",
        "user_email": "other@example.com",
        "name": "Duplicate",
    }
    resp2 = await client.post("/parents/", json=payload_dup)
    assert resp2.status_code == status.HTTP_400_BAD_REQUEST
    assert resp2.json()["detail"] == "Parent profile already exists for this user"


# ---------- Router: GET /parents/profile/{user_id} & /parents/{parent_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_read_profile_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        parent = await create_parent(session, user_id="user-api-3")
        child = await create_child(session, "Child P3", "CP3")
        await link_child_parent(session, child, parent)

    resp = await client.get(f"/parents/profile/{parent.user_id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["user_id"] == parent.user_id
    assert len(data["children"]) == 1
    assert data["children"][0]["name"] == "Child P3"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_read_profile_endpoint_not_found(client: AsyncClient):
    resp = await client.get("/parents/profile/unknown-user")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_parent_profile_by_id_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        parent = await create_parent(session, user_id="user-api-4")

    resp = await client.get(f"/parents/{parent.id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["id"] == parent.id
    assert data["user_id"] == "user-api-4"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_get_parent_profile_by_id_endpoint_not_found(client: AsyncClient):
    resp = await client.get("/parents/99999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


# ---------- Router: PUT /parents/{user_id}/fcm-token ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_register_fcm_token_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        parent = await create_parent(session, user_id="user-fcm-1")

    resp = await client.put(
        f"/parents/{parent.user_id}/fcm-token",
        json={"fcm_token": "token-123"},
    )
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    async with AsyncSessionLocal() as session:
        updated = await parents_crud.get_parent_profile_by_userid(
            session, parent.user_id
        )
        assert updated.fcm_token == "token-123"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_register_fcm_token_parent_not_found(client: AsyncClient):
    resp = await client.put(
        "/parents/unknown-user/fcm-token",
        json={"fcm_token": "token-xyz"},
    )
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


# ---------- Router: PATCH /parents/{parent_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_parent_profile_endpoint_happy_path(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        parent = await create_parent(session, user_id="user-api-5")

    payload = {
        "name": "New Name",
        "phone": "987654",
        "about_me": "Updated",
    }

    resp = await client.patch(f"/parents/{parent.id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["id"] == parent.id
    assert data["name"] == "New Name"
    assert data["phone"] == "987654"
    assert data["about_me"] == "Updated"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_parent_profile_endpoint_partial_payload(client: AsyncClient):
    async with AsyncSessionLocal() as session:
        parent = await create_parent(session, user_id="user-api-6")

    payload = {"about_me": "Just about me"}

    resp = await client.patch(f"/parents/{parent.id}", json=payload)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    assert data["id"] == parent.id
    assert data["about_me"] == "Just about me"


@pytest.mark.sociable
@pytest.mark.anyio
async def test_update_parent_profile_endpoint_not_found(client: AsyncClient):
    payload = {"name": "Does not matter"}

    resp = await client.patch("/parents/99999", json=payload)
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


# ---------- Router: DELETE /parents/{parent_id} ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_parent_endpoint_happy_path(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    async with AsyncSessionLocal() as session:
        parent = await create_parent(session, user_id="user-del-1")
        child = await create_child(session, "Child Del", "CD1")
        await link_child_parent(session, child, parent)

    async def fake_delete(db_arg, parent_id: int, grace_period_days: int):
        return {
            "success": True,
            "message": "ok",
            "parent_id": parent_id,
            "unlinked_children": [],
            "children_with_other_parents": [],
            "grace_period_days": grace_period_days,
        }

    monkeypatch.setattr(
        "domains.parents.router.delete_parent_and_handle_children", fake_delete
    )

    resp = await client.delete(f"/parents/{parent.id}", params={"grace_period_days": 21})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["success"] is True
    assert data["parent_id"] == parent.id
    assert data["grace_period_days"] == 21


@pytest.mark.sociable
@pytest.mark.anyio
async def test_delete_parent_endpoint_parent_not_found(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    async def fake_delete(db_arg, parent_id: int, grace_period_days: int):
        return {"success": False, "message": "Parent not found"}

    monkeypatch.setattr(
        "domains.parents.router.delete_parent_and_handle_children", fake_delete
    )

    resp = await client.delete("/parents/9999")
    assert resp.status_code == status.HTTP_404_NOT_FOUND
    assert resp.json()["detail"] == "Parent not found"


# ---------- Router: GET /parents/unlinked-children/list ----------


@pytest.mark.sociable
@pytest.mark.anyio
async def test_list_unlinked_children_endpoint_happy_path(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
):
    class DummyChild:
        def __init__(self, id: int, name: str):
            self.id = id
            self.name = name

    class DummyUnlinked:
        def __init__(
            self,
            id: int,
            child_id: int,
            unlinked_at: datetime,
            deletion_scheduled_at: datetime,
            days_until_deletion: int,
            child: DummyChild | None,
        ):
            self.id = id
            self.child_id = child_id
            self.unlinked_at = unlinked_at
            self.deletion_scheduled_at = deletion_scheduled_at
            self._days_until_deletion = days_until_deletion
            self.child = child

        @property
        def days_until_deletion(self) -> int:
            return self._days_until_deletion

    dummy_child = DummyChild(id=1, name="Unlinked Child")
    dummy_record = DummyUnlinked(
        id=10,
        child_id=1,
        unlinked_at=datetime.now(timezone.utc),
        deletion_scheduled_at=datetime.now(timezone.utc) + timedelta(days=14),
        days_until_deletion=14,
        child=dummy_child,
    )

    async def fake_get_all(db_arg):
        return [dummy_record]

    monkeypatch.setattr(
        "domains.parents.router.get_all_unlinked_children", fake_get_all
    )

    resp = await client.get("/parents/unlinked-children/list")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert len(data) == 1
    assert data[0]["child_id"] == 1
    assert data[0]["child_name"] == "Unlinked Child"
    assert data[0]["days_until_deletion"] == 14
