import pytest
from datetime import date
from typing import Any

from domains.children.schemas import (
    ChildBase,
    ChildCreate,
    ChildUpdate,
    ChildLinkRequest,
    ParentSummary,
    ChildResponse,
)


@pytest.mark.solitary
def test_child_create_happy_path_defaults_and_required_fields():
    child = ChildCreate(
        name="Alice",
        date_of_birth=date(2020, 1, 1),
    )

    assert child.name == "Alice"
    assert child.date_of_birth == date(2020, 1, 1)
    assert child.medical_history is None
    # default: lege lijst
    assert child.parent_ids == []


@pytest.mark.solitary
def test_child_create_with_parent_ids():
    child = ChildCreate(
        name="Bob",
        date_of_birth=date(2019, 5, 20),
        medical_history="allergic to penicillin",
        parent_ids=[1, 2],
    )

    assert child.name == "Bob"
    assert child.medical_history == "allergic to penicillin"
    assert child.parent_ids == [1, 2]


@pytest.mark.solitary
def test_child_create_rejects_missing_name():
    with pytest.raises(Exception):
        ChildCreate(
            # name ontbreekt
            date_of_birth=date(2020, 1, 1),
        )  # type: ignore[call-arg]


@pytest.mark.solitary
def test_child_create_rejects_invalid_date_type():
    with pytest.raises(Exception):
        ChildCreate(
            name="Alice",
            date_of_birth="not-a-date",
        )

    with pytest.raises(Exception):
        ChildCreate(
            name="Alice",
            date_of_birth=123,
        )

@pytest.mark.solitary
def test_child_update_exclude_unset_behavior():
    update = ChildUpdate(
        name="NewName",
        medical_history="updated history",
        # date_of_birth niet gezet
    )

    data = update.model_dump(exclude_unset=True)

    assert data == {
        "name": "NewName",
        "medical_history": "updated history",
    }
    assert "date_of_birth" not in data


@pytest.mark.solitary
def test_child_update_all_fields_none_are_included_when_set():
    update = ChildUpdate(
        name=None,
        date_of_birth=None,
        medical_history=None,
    )

    data = update.model_dump(exclude_unset=True)

    # Alle velden zijn expliciet gezet (naar None), dus blijven ze staan
    assert set(data.keys()) == {"name", "date_of_birth", "medical_history"}
    assert data["name"] is None
    assert data["date_of_birth"] is None
    assert data["medical_history"] is None


@pytest.mark.solitary
def test_child_link_request_happy_path():
    link = ChildLinkRequest(code="CHILD-1-ALI", parent_id=42)

    assert link.code == "CHILD-1-ALI"
    assert link.parent_id == 42


@pytest.mark.solitary
def test_child_link_request_invalid_parent_id_type_raises():
    with pytest.raises(Exception):
        ChildLinkRequest(code="CHILD-1-ALI", parent_id="not-int")  # type: ignore[arg-type]


@pytest.mark.solitary
def test_parent_summary_from_attributes_happy_path():
    class FakeParent:
        def __init__(self, id: int, name: str) -> None:
            self.id = id
            self.name = name

    parent_obj = FakeParent(id=1, name="Parent One")

    # from_attributes=True laat ons een object met attributes valideren.[web:135][web:150]
    parent = ParentSummary.model_validate(parent_obj)

    assert parent.id == 1
    assert parent.name == "Parent One"


@pytest.mark.solitary
def test_child_response_from_attributes_with_parents():
    class FakeParent:
        def __init__(self, id: int, name: str) -> None:
            self.id = id
            self.name = name

    class FakeChild:
        def __init__(
            self,
            id: int,
            name: str,
            date_of_birth: date,
            medical_history: str | None,
            code: str,
            parents: list[Any],
        ) -> None:
            self.id = id
            self.name = name
            self.date_of_birth = date_of_birth
            self.medical_history = medical_history
            self.code = code
            self.parents = parents

    parents = [FakeParent(1, "Parent One"), FakeParent(2, "Parent Two")]
    child_obj = FakeChild(
        id=10,
        name="Alice",
        date_of_birth=date(2020, 1, 1),
        medical_history="none",
        code="CHILD-10-ALI",
        parents=parents,
    )

    child = ChildResponse.model_validate(child_obj)

    assert child.id == 10
    assert child.name == "Alice"
    assert child.date_of_birth == date(2020, 1, 1)
    assert child.medical_history == "none"
    assert child.code == "CHILD-10-ALI"
    assert len(child.parents) == 2
    assert child.parents[0].id == 1
    assert child.parents[0].name == "Parent One"
    assert child.parents[1].id == 2
    assert child.parents[1].name == "Parent Two"


@pytest.mark.solitary
def test_child_response_from_attributes_missing_required_field_raises():
    class IncompleteChild:
        # laat bewust 'code' weg
        def __init__(self, id: int, name: str, date_of_birth: date) -> None:
            self.id = id
            self.name = name
            self.date_of_birth = date_of_birth

    child_obj = IncompleteChild(
        id=10,
        name="Alice",
        date_of_birth=date(2020, 1, 1),
    )

    with pytest.raises(Exception):
        ChildResponse.model_validate(child_obj)


@pytest.mark.solitary
def test_child_base_optional_medical_history():
    child = ChildBase(
        name="Alice",
        date_of_birth=date(2020, 1, 1),
    )

    assert child.medical_history is None

    child2 = ChildBase(
        name="Bob",
        date_of_birth=date(2019, 5, 20),
        medical_history="some history",
    )

    assert child2.medical_history == "some history"
