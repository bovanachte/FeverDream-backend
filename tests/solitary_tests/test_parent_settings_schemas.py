import pytest

from domains.parent_settings.schemas import (
    ParentSettingsBase,
    ParentSettingsCreate,
    ParentSettingsUpdate,
    ParentSettingsResponse,
)


@pytest.mark.solitary
def test_parent_settings_base_defaults():
    s = ParentSettingsBase()

    assert s.preferred_language == "English"
    assert s.temperature_unit == "C"
    assert s.push_notifications is True
    assert s.quiet_hours == "22:00 - 07:00"
    assert s.attention_temp == 37.5
    assert s.fever_temp == 38.0
    assert s.high_fever_temp == 38.5
    assert s.low_temp == 35.0
    assert s.rapid_rise_alert is True
    assert s.rapid_drop_alert is False
    assert s.repeat_alerts == "Never"


@pytest.mark.solitary
def test_parent_settings_create_inherits_defaults_and_allows_override():
    s = ParentSettingsCreate(
        preferred_language="Dutch",
        temperature_unit="F",
        push_notifications=False,
        repeat_alerts="Every 30 minutes",
    )

    assert s.preferred_language == "Dutch"
    assert s.temperature_unit == "F"
    assert s.push_notifications is False
    assert s.repeat_alerts == "Every 30 minutes"
    assert s.fever_temp == 38.0


@pytest.mark.solitary
def test_parent_settings_update_exclude_unset_behavior():
    u = ParentSettingsUpdate(
        preferred_language="Dutch",
        push_notifications=False,
    )

    data = u.model_dump(exclude_unset=True)

    assert data == {
        "preferred_language": "Dutch",
        "push_notifications": False,
    }
    assert "temperature_unit" not in data
    assert "fever_temp" not in data


@pytest.mark.solitary
def test_parent_settings_update_all_fields_set_to_none_are_included_when_set():
    u = ParentSettingsUpdate(
        preferred_language=None,
        temperature_unit=None,
        push_notifications=None,
        quiet_hours=None,
        attention_temp=None,
        fever_temp=None,
        high_fever_temp=None,
        low_temp=None,
        rapid_rise_alert=None,
        rapid_drop_alert=None,
        repeat_alerts=None,
    )

    data = u.model_dump(exclude_unset=True)

    assert set(data.keys()) == {
        "preferred_language",
        "temperature_unit",
        "push_notifications",
        "quiet_hours",
        "attention_temp",
        "fever_temp",
        "high_fever_temp",
        "low_temp",
        "rapid_rise_alert",
        "rapid_drop_alert",
        "repeat_alerts",
    }
    assert all(value is None for value in data.values())


@pytest.mark.solitary
def test_parent_settings_response_from_attributes_happy_path():
    class FakeSettings:
        def __init__(self) -> None:
            self.id = 1
            self.parent_id = 10
            self.preferred_language = "Dutch"
            self.temperature_unit = "C"
            self.push_notifications = True
            self.quiet_hours = "21:00 - 07:00"
            self.attention_temp = 37.7
            self.fever_temp = 38.2
            self.high_fever_temp = 39.0
            self.low_temp = 35.5
            self.rapid_rise_alert = True
            self.rapid_drop_alert = True
            self.repeat_alerts = "Hourly"

    obj = FakeSettings()

    resp = ParentSettingsResponse.model_validate(obj)

    assert resp.id == 1
    assert resp.parent_id == 10
    assert resp.preferred_language == "Dutch"
    assert resp.temperature_unit == "C"
    assert resp.push_notifications is True
    assert resp.quiet_hours == "21:00 - 07:00"
    assert resp.attention_temp == 37.7
    assert resp.fever_temp == 38.2
    assert resp.high_fever_temp == 39.0
    assert resp.low_temp == 35.5
    assert resp.rapid_rise_alert is True
    assert resp.rapid_drop_alert is True
    assert resp.repeat_alerts == "Hourly"


@pytest.mark.solitary
def test_parent_settings_response_defaults_when_missing_optional_fields():
    class MinimalSettings:
        def __init__(self) -> None:
            self.id = 2
            self.parent_id = 20

    obj = MinimalSettings()

    resp = ParentSettingsResponse.model_validate(obj)

    assert resp.id == 2
    assert resp.parent_id == 20
    assert resp.preferred_language == "English"
    assert resp.temperature_unit == "C"
    assert resp.push_notifications is True
    assert resp.quiet_hours == "22:00 - 07:00"
    assert resp.attention_temp == 37.5
    assert resp.fever_temp == 38.0
    assert resp.high_fever_temp == 38.5
    assert resp.low_temp == 35.0
    assert resp.rapid_rise_alert is True
    assert resp.rapid_drop_alert is False
    assert resp.repeat_alerts == "Never"


@pytest.mark.solitary
def test_parent_settings_response_missing_required_id_raises():
    class IncompleteSettings:
        def __init__(self) -> None:
            # id ontbreekt
            self.parent_id = 1

    obj = IncompleteSettings()

    with pytest.raises(Exception):
        ParentSettingsResponse.model_validate(obj)


@pytest.mark.solitary
def test_parent_settings_response_invalid_type_raises():
    class BadTypes:
        def __init__(self) -> None:
            self.id = "not-int"
            self.parent_id = "not-int"

    obj = BadTypes()

    with pytest.raises(Exception):
        ParentSettingsResponse.model_validate(obj)
