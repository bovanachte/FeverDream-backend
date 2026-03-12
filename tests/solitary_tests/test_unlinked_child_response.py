# tests/solitary_tests/test_unlinked_child_response.py

import pytest
from datetime import datetime, timezone

from domains.unlinked_children.schemas import UnlinkedChildResponse


class DummyChild:
    def __init__(
        self,
        *,
        id: int = 1,
        child_id: int = 2,
        unlinked_at: datetime,
        deletion_scheduled_at: datetime,
        days_until_deletion: int,
        child_name: str | None = None,
    ):
        self.id = id
        self.child_id = child_id
        self.unlinked_at = unlinked_at
        self.deletion_scheduled_at = deletion_scheduled_at
        self.days_until_deletion = days_until_deletion
        self.child_name = child_name

@pytest.mark.solitary
def test_unlinked_child_response_from_dict_happy_path():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    payload = {
        "id": 1,
        "child_id": 2,
        "unlinked_at": now,
        "deletion_scheduled_at": now,
        "days_until_deletion": 3,
        "child_name": "Alice",
    }

    model = UnlinkedChildResponse(**payload)

    assert model.id == 1
    assert model.child_id == 2
    assert model.unlinked_at == now
    assert model.deletion_scheduled_at == now
    assert model.days_until_deletion == 3
    assert model.child_name == "Alice"


@pytest.mark.solitary
def test_unlinked_child_response_child_name_defaults_to_none():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    payload = {
        "id": 1,
        "child_id": 2,
        "unlinked_at": now,
        "deletion_scheduled_at": now,
        "days_until_deletion": 3,
    }

    model = UnlinkedChildResponse(**payload)

    assert model.child_name is None


@pytest.mark.solitary
def test_unlinked_child_response_invalid_types_raise_validation_error():
    from pydantic import ValidationError

    payload = {
        "id": "not-an-int",
        "child_id": 2,
        "unlinked_at": "not-a-datetime",
        "deletion_scheduled_at": "also-not-a-datetime",
        "days_until_deletion": "three",
    }

    with pytest.raises(ValidationError):
        UnlinkedChildResponse(**payload)

@pytest.mark.solitary
def test_unlinked_child_response_from_attributes_happy_path():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    obj = DummyChild(
        id=10,
        child_id=20,
        unlinked_at=now,
        deletion_scheduled_at=now,
        days_until_deletion=5,
        child_name="Bob",
    )

    model = UnlinkedChildResponse.model_validate(obj, from_attributes=True)

    assert model.id == 10
    assert model.child_id == 20
    assert model.unlinked_at == now
    assert model.deletion_scheduled_at == now
    assert model.days_until_deletion == 5
    assert model.child_name == "Bob"


@pytest.mark.solitary
def test_unlinked_child_response_from_attributes_missing_optional_name_is_none():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    obj = DummyChild(
        id=10,
        child_id=20,
        unlinked_at=now,
        deletion_scheduled_at=now,
        days_until_deletion=0,
        child_name=None,
    )

    model = UnlinkedChildResponse.model_validate(obj, from_attributes=True)

    assert model.child_name is None


@pytest.mark.solitary
def test_unlinked_child_response_from_attributes_invalid_attr_types_raise():
    from pydantic import ValidationError

    class BadDummy:
        def __init__(self):
            self.id = "x"
            self.child_id = "y"
            self.unlinked_at = "nope"
            self.deletion_scheduled_at = "nope"
            self.days_until_deletion = "z"
            self.child_name = 123

    obj = BadDummy()

    with pytest.raises(ValidationError):
        UnlinkedChildResponse.model_validate(obj, from_attributes=True)
