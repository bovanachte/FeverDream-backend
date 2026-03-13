import pytest
from datetime import datetime, timezone

from domains.last_week_fever.schemas import LastWeekFeverResponse


@pytest.mark.solitary
def test_last_week_fever_response_happy_path_from_attributes():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 2, 12, 0, tzinfo=timezone.utc)

    class FakeLastWeekFever:
        def __init__(self) -> None:
            self.id = 1
            self.child_id = 10
            self.fever_day_count = 3
            self.max_temp = 39.2
            self.min_temp = 37.0
            self.seizure_count = 1
            self.medication_count = 2
            self.last_updated = "2025-01-02T12:00:00+00:00"
            self.date_created = created
            self.date_modified = modified

    obj = FakeLastWeekFever()

    resp = LastWeekFeverResponse.model_validate(obj)

    assert resp.id == 1
    assert resp.child_id == 10
    assert resp.fever_day_count == 3
    assert resp.max_temp == 39.2
    assert resp.min_temp == 37.0
    assert resp.seizure_count == 1
    assert resp.medication_count == 2
    assert resp.last_updated == "2025-01-02T12:00:00+00:00"
    assert resp.date_created == created
    assert resp.date_modified == modified


@pytest.mark.solitary
def test_last_week_fever_response_defaults_for_optional_and_zero_fields():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    class MinimalLastWeekFever:
        def __init__(self) -> None:
            self.id = 2
            self.child_id = 20
            self.date_created = created
            self.date_modified = modified

    obj = MinimalLastWeekFever()

    resp = LastWeekFeverResponse.model_validate(obj)

    assert resp.id == 2
    assert resp.child_id == 20
    assert resp.fever_day_count == 0
    assert resp.max_temp is None
    assert resp.min_temp is None
    assert resp.seizure_count == 0
    assert resp.medication_count == 0
    assert resp.last_updated is None
    assert resp.date_created == created
    assert resp.date_modified == modified


@pytest.mark.solitary
def test_last_week_fever_response_accepts_plain_dict_input_happy_path():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    data = {
        "id": 5,
        "child_id": 99,
        "fever_day_count": 2,
        "max_temp": 38.8,
        "min_temp": 36.9,
        "seizure_count": 1,
        "medication_count": 4,
        "last_updated": None,
        "date_created": created,
        "date_modified": modified,
    }

    resp = LastWeekFeverResponse(**data)

    assert resp.id == 5
    assert resp.child_id == 99
    assert resp.fever_day_count == 2
    assert resp.max_temp == 38.8
    assert resp.min_temp == 36.9
    assert resp.seizure_count == 1
    assert resp.medication_count == 4
    assert resp.last_updated is None
    assert resp.date_created == created
    assert resp.date_modified == modified


@pytest.mark.solitary
def test_last_week_fever_response_parses_datetime_strings():
    resp = LastWeekFeverResponse(
        id=3,
        child_id=30,
        date_created="2025-01-01T12:00:00+00:00",
        date_modified="2025-01-01T13:00:00+00:00",
    )

    assert isinstance(resp.date_created, datetime)
    assert isinstance(resp.date_modified, datetime)
    assert resp.date_created.year == 2025
    assert resp.date_created.tzinfo is not None


@pytest.mark.solitary
def test_last_week_fever_response_missing_required_child_id_raises():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    class IncompleteLastWeekFever:
        def __init__(self) -> None:
            self.id = 3
            self.date_created = created
            self.date_modified = created

    obj = IncompleteLastWeekFever()

    with pytest.raises(Exception):
        LastWeekFeverResponse.model_validate(obj)


@pytest.mark.solitary
def test_last_week_fever_response_missing_date_created_raises():
    modified = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    class MissingCreated:
        def __init__(self) -> None:
            self.id = 4
            self.child_id = 40
            self.date_modified = modified

    obj = MissingCreated()

    with pytest.raises(Exception):
        LastWeekFeverResponse.model_validate(obj)


@pytest.mark.solitary
def test_last_week_fever_response_invalid_types_raise():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    with pytest.raises(Exception):
        LastWeekFeverResponse(
            id=1,
            child_id="not-int",
            date_created=created,
            date_modified=modified,
        )

    with pytest.raises(Exception):
        LastWeekFeverResponse(
            id=2,
            child_id=1,
            max_temp="high",
            date_created=created,
            date_modified=modified,
        )


@pytest.mark.solitary
def test_last_week_fever_response_all_zero_counts_and_no_temps_edge_case():
    created = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    modified = datetime(2025, 1, 1, 12, 5, tzinfo=timezone.utc)

    resp = LastWeekFeverResponse(
        id=6,
        child_id=60,
        fever_day_count=0,
        max_temp=None,
        min_temp=None,
        seizure_count=0,
        medication_count=0,
        last_updated=None,
        date_created=created,
        date_modified=modified,
    )

    assert resp.fever_day_count == 0
    assert resp.max_temp is None
    assert resp.min_temp is None
    assert resp.seizure_count == 0
    assert resp.medication_count == 0
    assert resp.last_updated is None
