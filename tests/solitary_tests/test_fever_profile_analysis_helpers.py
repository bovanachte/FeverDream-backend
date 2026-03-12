import pytest
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Any

from domains.fever_profile.service import (
    _analyze_hourly_distribution,
    _find_peak_fever_period,
    _analyze_medication_effectiveness,
    _find_closest_reading_before,
    _find_temperature_drop_after,
    _calculate_overall_statistics,
)


class FakeReading:
    def __init__(self, recorded_at: datetime, value: float) -> None:
        self.recorded_at = recorded_at
        self.value = value


class FakeEvent:
    def __init__(
        self,
        occurred_at: datetime,
        child_id: int = 1,
        medication_name: str | None = None,
    ) -> None:
        self.occurred_at = occurred_at
        self.child_id = child_id
        self.medication_name = medication_name


@pytest.mark.solitary
def test_analyze_hourly_distribution_no_readings_edge_case():
    result = _analyze_hourly_distribution([], fever_threshold=38.0)

    assert len(result) == 24
    assert all(isinstance(k, str) for k in result.keys())
    assert all(v == 0.0 for v in result.values())


@pytest.mark.solitary
def test_analyze_hourly_distribution_mixed_fever_and_normal():
    base = datetime(2025, 1, 1, 0, 0, tzinfo=timezone.utc)

    readings = [
        FakeReading(base.replace(hour=10), 37.0),
        FakeReading(base.replace(hour=10, minute=30), 38.5),
        FakeReading(base.replace(hour=10, minute=45), 39.0),
        FakeReading(base.replace(hour=11), 37.5),
    ]

    result = _analyze_hourly_distribution(readings, fever_threshold=38.0)

    assert result["10"] == pytest.approx(round(2 / 3, 4))
    assert result["11"] == 0.0
    assert result["0"] == 0.0

@pytest.mark.solitary
def test_find_peak_fever_period_empty_distribution_edge_case():
    start, end, freq = _find_peak_fever_period({})

    assert start is None
    assert end is None
    assert freq is None


@pytest.mark.solitary
def test_find_peak_fever_period_simple_block_happy_path():
    hourly = {str(h): 0.0 for h in range(24)}
    for h in range(4, 8):
        hourly[str(h)] = 0.5

    start, end, freq = _find_peak_fever_period(hourly)

    assert start == 4
    assert end == 7
    assert freq == pytest.approx(0.5)


@pytest.mark.solitary
def test_find_peak_fever_period_wrap_around_midnight():
    hourly = {str(h): 0.0 for h in range(24)}
    for h in [22, 23, 0, 1]:
        hourly[str(h)] = 0.6

    start, end, freq = _find_peak_fever_period(hourly)

    assert start in (22, 23, 0, 1)
    assert freq == pytest.approx(0.6)

@pytest.mark.solitary
def test_find_closest_reading_before_happy_path():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    times = [
        now - timedelta(minutes=30),
        now - timedelta(minutes=10),
        now - timedelta(minutes=5),
    ]
    readings = {t: FakeReading(t, 38.0) for t in times}
    sorted_times = sorted(readings.keys())

    result = _find_closest_reading_before(
        target_time=now,
        sorted_times=sorted_times,
        readings_dict=readings,
        max_minutes_before=20,
    )

    assert result is readings[times[2]]


@pytest.mark.solitary
def test_find_closest_reading_before_none_when_too_old():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    t_old = now - timedelta(minutes=30)
    readings = {t_old: FakeReading(t_old, 38.0)}
    sorted_times = sorted(readings.keys())

    result = _find_closest_reading_before(
        target_time=now,
        sorted_times=sorted_times,
        readings_dict=readings,
        max_minutes_before=15,
    )

    assert result is None


@pytest.mark.solitary
def test_find_closest_reading_before_none_when_no_readings():
    now = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    result = _find_closest_reading_before(
        target_time=now,
        sorted_times=[],
        readings_dict={},
        max_minutes_before=15,
    )

    assert result is None

@pytest.mark.solitary
def test_find_temperature_drop_after_success_within_window():
    event_time = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    t1 = event_time + timedelta(minutes=10)
    t2 = event_time + timedelta(minutes=20)

    readings = {
        t1: FakeReading(t1, 38.2),
        t2: FakeReading(t2, 37.4),
    }
    sorted_times = sorted(readings.keys())

    drop_reading, minutes = _find_temperature_drop_after(
        event_time=event_time,
        sorted_times=sorted_times,
        readings_dict=readings,
        baseline_temp=38.5,
        window_minutes=60,
        min_drop_celsius=0.3,
    )

    assert drop_reading is readings[t2]
    assert minutes == 20


@pytest.mark.solitary
def test_find_temperature_drop_after_no_drop_edge_case():
    event_time = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    t1 = event_time + timedelta(minutes=10)
    readings = {t1: FakeReading(t1, 38.4)}
    sorted_times = sorted(readings.keys())

    drop_reading, minutes = _find_temperature_drop_after(
        event_time=event_time,
        sorted_times=sorted_times,
        readings_dict=readings,
        baseline_temp=38.5,
        window_minutes=60,
        min_drop_celsius=0.3,
    )

    assert drop_reading is None
    assert minutes is None


@pytest.mark.solitary
def test_find_temperature_drop_after_no_readings_in_window():
    event_time = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    t1 = event_time + timedelta(minutes=90)
    readings = {t1: FakeReading(t1, 37.0)}
    sorted_times = sorted(readings.keys())

    drop_reading, minutes = _find_temperature_drop_after(
        event_time=event_time,
        sorted_times=sorted_times,
        readings_dict=readings,
        baseline_temp=38.5,
        window_minutes=60,
        min_drop_celsius=0.3,
    )

    assert drop_reading is None
    assert minutes is None

@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_medication_effectiveness_happy_path():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    readings = [
        FakeReading(base - timedelta(minutes=5), 39.0),
        FakeReading(base + timedelta(minutes=10), 38.0),
        FakeReading(base + timedelta(minutes=30), 37.4),
    ]
    events = [
        FakeEvent(occurred_at=base, medication_name="Paracetamol")
    ]

    stats = await _analyze_medication_effectiveness(
        readings=readings,
        medication_events=events,
        fever_threshold=38.0,
    )

    assert "Paracetamol" in stats
    paracetamol = stats["Paracetamol"]
    assert paracetamol["sample_count"] == 1
    assert paracetamol["effectiveness_rate"] == pytest.approx(1.0)
    assert paracetamol["avg_time_to_drop_minutes"] is not None
    assert paracetamol["avg_temp_drop_celsius"] is not None


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_medication_effectiveness_no_readings_edge_case():
    events = [
        FakeEvent(
            occurred_at=datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc),
            medication_name="Paracetamol",
        )
    ]

    stats = await _analyze_medication_effectiveness(
        readings=[],
        medication_events=events,
        fever_threshold=38.0,
    )

    assert stats == {}


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_medication_effectiveness_event_without_medication_name_ignored():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)
    readings = [FakeReading(base - timedelta(minutes=5), 39.0)]
    events = [FakeEvent(occurred_at=base, medication_name=None)]

    stats = await _analyze_medication_effectiveness(
        readings=readings,
        medication_events=events,
        fever_threshold=38.0,
    )

    assert stats == {}


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_medication_effectiveness_no_drop_after_event():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    readings = [
        FakeReading(base - timedelta(minutes=5), 39.0),
        FakeReading(base + timedelta(minutes=10), 38.9),
    ]
    events = [
        FakeEvent(occurred_at=base, medication_name="Ibuprofen"),
    ]

    stats = await _analyze_medication_effectiveness(
        readings=readings,
        medication_events=events,
        fever_threshold=38.0,
    )

    ibuprofen = stats["Ibuprofen"]
    assert ibuprofen["sample_count"] == 1
    assert ibuprofen["effectiveness_rate"] == 0.0
    assert ibuprofen["avg_time_to_drop_minutes"] is None
    assert ibuprofen["avg_temp_drop_celsius"] is None

@pytest.mark.solitary
def test_calculate_overall_statistics_no_readings_edge_case():
    stats = _calculate_overall_statistics([], fever_threshold=38.0)

    assert stats["total_episodes"] == 0
    assert stats["avg_duration"] is None
    assert stats["highest_temp"] is None


@pytest.mark.solitary
def test_calculate_overall_statistics_single_episode_happy_path():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    readings = [
        FakeReading(base, 37.0),
        FakeReading(base + timedelta(minutes=5), 38.1),
        FakeReading(base + timedelta(minutes=15), 39.0),
        FakeReading(base + timedelta(minutes=30), 37.5),
    ]

    stats = _calculate_overall_statistics(readings, fever_threshold=38.0)

    assert stats["total_episodes"] == 1
    assert stats["avg_duration"] == pytest.approx(25.0, rel=1e-2)
    assert stats["highest_temp"] == pytest.approx(39.0, rel=1e-2)


@pytest.mark.solitary
def test_calculate_overall_statistics_multiple_episodes():
    base = datetime(2025, 1, 1, 12, 0, tzinfo=timezone.utc)

    readings = [
        FakeReading(base, 37.0),
        FakeReading(base + timedelta(minutes=5), 38.2),
        FakeReading(base + timedelta(minutes=15), 37.5),

        FakeReading(base + timedelta(minutes=30), 38.5),
        FakeReading(base + timedelta(minutes=45), 37.8),
    ]

    stats = _calculate_overall_statistics(readings, fever_threshold=38.0)

    assert stats["total_episodes"] == 2
    assert stats["avg_duration"] is not None
    assert stats["highest_temp"] == pytest.approx(38.5, rel=1e-2)
