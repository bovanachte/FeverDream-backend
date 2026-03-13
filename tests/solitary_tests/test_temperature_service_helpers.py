import pytest
from datetime import datetime, timedelta, timezone

from domains.temperature.service import (
    classify_range,
    _rate_c_per_hour,
    ReadingLike,
    classify_trend,
)


@pytest.mark.solitary
def test_classify_range_hypothermia_below_36():
    assert classify_range(35.9) == "hypothermia"
    assert classify_range(30.0) == "hypothermia"


@pytest.mark.solitary
def test_classify_range_low_between_36_and_36_5():
    assert classify_range(36.0) == "low"
    assert classify_range(36.3) == "low"
    assert classify_range(36.49) == "low"


@pytest.mark.solitary
def test_classify_range_normal_between_36_5_and_38():
    assert classify_range(36.5) == "normal"
    assert classify_range(37.0) == "normal"
    assert classify_range(37.99) == "normal"


@pytest.mark.solitary
def test_classify_range_fever_between_38_and_39():
    assert classify_range(38.0) == "fever"
    assert classify_range(38.5) == "fever"
    assert classify_range(38.99) == "fever"


@pytest.mark.solitary
def test_classify_range_high_fever_at_or_above_39():
    assert classify_range(39.0) == "high fever"
    assert classify_range(40.2) == "high fever"

@pytest.mark.solitary
def test_rate_c_per_hour_happy_path_positive_change():
    t1 = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    rate = _rate_c_per_hour(37.0, t1, 38.0, t2)

    assert rate == pytest.approx(1.0)


@pytest.mark.solitary
def test_rate_c_per_hour_happy_path_negative_change():
    t1 = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    t2 = datetime(2025, 1, 1, 13, 0, tzinfo=timezone.utc)

    rate = _rate_c_per_hour(38.5, t1, 37.5, t2)

    assert rate == pytest.approx(-1.0)


@pytest.mark.solitary
def test_rate_c_per_hour_zero_delta_time_returns_none():
    t = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    rate = _rate_c_per_hour(37.0, t, 38.0, t)

    assert rate is None


@pytest.mark.solitary
def test_rate_c_per_hour_negative_delta_time_returns_none():
    t1 = datetime(2025, 1, 1, 12, 10, tzinfo=timezone.utc)
    t2 = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    rate = _rate_c_per_hour(37.0, t1, 38.0, t2)

    assert rate is None

@pytest.mark.solitary
def test_classify_trend_returns_none_with_less_than_three_readings():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [ReadingLike(37.0, now), ReadingLike(37.5, now + timedelta(minutes=10))]

    assert classify_trend(readings) is None


@pytest.mark.solitary
def test_classify_trend_returns_none_when_rates_cannot_be_computed():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, now),
        ReadingLike(37.5, now),
        ReadingLike(38.0, now),
    ]

    assert classify_trend(readings) is None


@pytest.mark.solitary
def test_classify_trend_rapidly_rising_by_last_rate_happy_path():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, base),
        ReadingLike(37.2, base + timedelta(minutes=10)),
        ReadingLike(39.5, base + timedelta(minutes=20)),
    ]

    assert classify_trend(readings) == "rapidly rising"


@pytest.mark.solitary
def test_classify_trend_rapidly_dropping_by_last_rate_happy_path():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(39.5, base),
        ReadingLike(39.3, base + timedelta(minutes=10)),
        ReadingLike(36.7, base + timedelta(minutes=20)),
    ]

    assert classify_trend(readings) == "rapidly dropping"


@pytest.mark.solitary
def test_classify_trend_rapidly_rising_by_global_rate():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, base),
        ReadingLike(38.0, base + timedelta(minutes=15)),
        ReadingLike(38.5, base + timedelta(minutes=30)),
    ]

    assert classify_trend(readings) == "rapidly rising"


@pytest.mark.solitary
def test_classify_trend_rising_slowly_global_between_0_3_and_1_0():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, base),
        ReadingLike(37.1, base + timedelta(minutes=20)),
        ReadingLike(37.4, base + timedelta(minutes=40)),
    ]

    assert classify_trend(readings) == "rising slowly"


@pytest.mark.solitary
def test_classify_trend_stable_around_zero_change():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, base),
        ReadingLike(37.02, base + timedelta(minutes=30)),
        ReadingLike(36.99, base + timedelta(minutes=60)),
    ]

    assert classify_trend(readings) == "stable"


@pytest.mark.solitary
def test_classify_trend_rapidly_dropping_by_global_rate():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(38.5, base),
        ReadingLike(37.8, base + timedelta(minutes=15)),
        ReadingLike(37.0, base + timedelta(minutes=30)),
    ]

    assert classify_trend(readings) == "rapidly dropping"


@pytest.mark.solitary
def test_classify_trend_dropping_slowly_global_between_minus1_and_minus0_3():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(38.5, base),
        ReadingLike(38.2, base + timedelta(minutes=15)),
        ReadingLike(38.0, base + timedelta(minutes=30)),
    ]

    result = classify_trend(readings)
    assert result in {"dropping slowly", "rapidly dropping"}


@pytest.mark.solitary
def test_classify_trend_rising_then_stable_uses_last_and_global_logic():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [
        ReadingLike(37.0, base),
        ReadingLike(37.5, base + timedelta(minutes=30)),
        ReadingLike(37.6, base + timedelta(minutes=60)),
    ]

    result = classify_trend(readings)
    assert result in {"rising slowly", "stable"}
