import pytest
from typing import Any

from domains.parents.schemas import (
    ChildSummary,
    ParentProfileBase,
    ParentProfileCreate,
    ParentProfileUpdate,
    ParentProfileResponse,
)


@pytest.mark.solitary
def test_child_summary_from_attributes_happy_path():
    class FakeChild:
        def __init__(self) -> None:
            self.id = 1
            self.name = "Alice"
            self.code = "CHILD-1-ALI"

    obj = FakeChild()

    child = ChildSummary.model_validate(obj)

    assert child.id == 1
    assert child.name == "Alice"
    assert child.code == "CHILD-1-ALI"


@pytest.mark.solitary
def test_child_summary_invalid_types_raise():
    with pytest.raises(Exception):
        ChildSummary(id="not-int", name="Alice", code="X")  # type: ignore[arg-type]


@pytest.mark.solitary
def test_parent_profile_base_defaults_and_fields():
    p = ParentProfileBase(name="Parent One")

    assert p.name == "Parent One"
    assert p.phone is None
    assert p.about_me is None

    p2 = ParentProfileBase(name="Parent Two", phone="0123", about_me="About text")

    assert p2.phone == "0123"
    assert p2.about_me == "About text"


@pytest.mark.solitary
def test_parent_profile_create_happy_path_with_email_validation():
    p = ParentProfileCreate(
        name="Parent One",
        user_id="user-123",
        user_email="parent@example.com",
    )

    assert p.name == "Parent One"
    assert p.user_id == "user-123"
    assert str(p.user_email) == "parent@example.com"


@pytest.mark.solitary
def test_parent_profile_create_invalid_email_sad_path():
    with pytest.raises(Exception):
        ParentProfileCreate(
            name="Parent One",
            user_id="user-123",
            user_email="not-an-email",
        )


@pytest.mark.solitary
def test_parent_profile_update_exclude_unset_behavior():
    u = ParentProfileUpdate(
        name="New Name",
        # phone en about_me niet gezet
    )

    data = u.model_dump(exclude_unset=True)

    assert data == {"name": "New Name"}
    assert "phone" not in data
    assert "about_me" not in data


@pytest.mark.solitary
def test_parent_profile_update_all_fields_set_to_none_are_included():
    u = ParentProfileUpdate(
        name=None,
        phone=None,
        about_me=None,
    )

    data = u.model_dump(exclude_unset=True)

    assert set(data.keys()) == {"name", "phone", "about_me"}
    assert data["name"] is None
    assert data["phone"] is None
    assert data["about_me"] is None


@pytest.mark.solitary
def test_parent_profile_response_from_attributes_with_children():
    class FakeChild:
        def __init__(self, id: int, name: str, code: str) -> None:
            self.id = id
            self.name = name
            self.code = code

    class FakeParent:
        def __init__(self) -> None:
            self.id = 10
            self.user_id = "user-123"
            self.user_email = "parent@example.com"
            self.name = "Parent One"
            self.phone = "0123"
            self.about_me = "About text"
            self.children = [
                FakeChild(1, "Alice", "CHILD-1-ALI"),
                FakeChild(2, "Bob", "CHILD-2-BOB"),
            ]

    obj = FakeParent()

    resp = ParentProfileResponse.model_validate(obj)

    assert resp.id == 10
    assert resp.user_id == "user-123"
    assert str(resp.user_email) == "parent@example.com"
    assert resp.name == "Parent One"
    assert resp.phone == "0123"
    assert resp.about_me == "About text"
    assert len(resp.children) == 2
    assert resp.children[0].id == 1
    assert resp.children[0].name == "Alice"
    assert resp.children[0].code == "CHILD-1-ALI"


@pytest.mark.solitary
def test_parent_profile_response_defaults_children_empty_list():
    class FakeParentNoChildren:
        def __init__(self) -> None:
            self.id = 11
            self.user_id = "user-456"
            self.user_email = "other@example.com"
            self.name = "Parent Two"
            self.phone = None
            self.about_me = None
            self.children = []

    obj = FakeParentNoChildren()

    resp = ParentProfileResponse.model_validate(obj)

    assert resp.id == 11
    assert resp.user_id == "user-456"
    assert str(resp.user_email) == "other@example.com"
    assert resp.children == []


@pytest.mark.solitary
def test_parent_profile_response_missing_required_fields_raise():
    class IncompleteParent:
        def __init__(self) -> None:
            self.id = 99
            self.name = "Parent"

    obj = IncompleteParent()

    with pytest.raises(Exception):
        ParentProfileResponse.model_validate(obj)
