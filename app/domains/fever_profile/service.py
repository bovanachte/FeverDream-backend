from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Dict, Optional, Tuple
from collections import defaultdict

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.temperature.models import TemperatureReading
from app.domains.events.models import Event
from app.domains.fever_profile.models import FeverProfile


async def analyze_fever_profile(
    db: AsyncSession,
    child_id: int,
    analysis_period_days: int = 30,
    min_fever_threshold: float = 38.0,
) -> Dict:
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=analysis_period_days)

    temp_result = await db.execute(
        select(TemperatureReading)
        .where(
            and_(
                TemperatureReading.child_id == child_id,
                TemperatureReading.recorded_at >= start_date,
            )
        )
        .order_by(TemperatureReading.recorded_at)
    )
    all_readings = list(temp_result.scalars())

    events_result = await db.execute(
        select(Event)
        .where(
            and_(
                Event.child_id == child_id,
                Event.type == "medication",
                Event.occurred_at >= start_date,
            )
        )
        .order_by(Event.occurred_at)
    )
    medication_events = list(events_result.scalars())

    hourly_distribution = _analyze_hourly_distribution(
        all_readings, min_fever_threshold
    )

    peak_start, peak_end, peak_freq = _find_peak_fever_period(hourly_distribution)

    medication_stats = await _analyze_medication_effectiveness(
        all_readings, medication_events, min_fever_threshold
    )

    overall_stats = _calculate_overall_statistics(
        all_readings, min_fever_threshold
    )

    return {
        "hourly_fever_distribution": hourly_distribution,
        "peak_fever_start_hour": peak_start,
        "peak_fever_end_hour": peak_end,
        "peak_fever_frequency": peak_freq,
        "medication_effectiveness": medication_stats,
        "total_fever_episodes": overall_stats["total_episodes"],
        "avg_fever_duration_minutes": overall_stats["avg_duration"],
        "highest_recorded_temp": overall_stats["highest_temp"],
        "last_analyzed": now.isoformat(),
        "analysis_period_days": analysis_period_days,
    }


def _analyze_hourly_distribution(
    readings: List[TemperatureReading],
    fever_threshold: float,
) -> Dict[str, float]:

    hourly_counts = defaultdict(int)
    hourly_fever_counts = defaultdict(int)

    for reading in readings:
        hour = reading.recorded_at.hour
        hourly_counts[hour] += 1
        if reading.value >= fever_threshold:
            hourly_fever_counts[hour] += 1

    hourly_distribution = {}
    for hour in range(24):
        total = hourly_counts.get(hour, 0)
        if total > 0:
            fever_count = hourly_fever_counts.get(hour, 0)
            hourly_distribution[str(hour)] = round(fever_count / total, 4)
        else:
            hourly_distribution[str(hour)] = 0.0

    return hourly_distribution


def _find_peak_fever_period(
    hourly_distribution: Dict[str, float],
) -> Tuple[Optional[int], Optional[int], Optional[float]]:

    if not hourly_distribution:
        return None, None, None

    hours = [(int(h), freq) for h, freq in hourly_distribution.items()]
    hours.sort(key=lambda x: x[0])

    if not hours:
        return None, None, None

    window_size = 4
    best_start = 0
    best_end = window_size - 1
    best_avg = 0.0

    for start_idx in range(24):
        window_freqs = []
        for offset in range(window_size):
            hour_idx = (start_idx + offset) % 24
            freq = hourly_distribution.get(str(hour_idx), 0.0)
            window_freqs.append(freq)
        
        avg_freq = sum(window_freqs) / len(window_freqs) if window_freqs else 0.0
        
        if avg_freq > best_avg:
            best_avg = avg_freq
            best_start = start_idx
            best_end = (start_idx + window_size - 1) % 24

    return best_start, best_end, round(best_avg, 4)


async def _analyze_medication_effectiveness(
    readings: List[TemperatureReading],
    medication_events: List[Event],
    fever_threshold: float,
) -> Dict[str, Dict]:

    medication_stats = defaultdict(lambda: {
        "total_samples": 0,
        "successful_drops": 0,
        "time_to_drop_list": [],
        "temp_drop_list": [],
    })

    readings_by_time = {r.recorded_at: r for r in readings}
    sorted_reading_times = sorted(readings_by_time.keys())

    for event in medication_events:
        if not event.medication_name:
            continue

        event_time = event.occurred_at
        
        temp_before = _find_closest_reading_before(
            event_time, sorted_reading_times, readings_by_time
        )
        
        if not temp_before or temp_before.value < fever_threshold:
            continue

        temp_after, minutes_to_drop = _find_temperature_drop_after(
            event_time, sorted_reading_times, readings_by_time, 
            temp_before.value, window_minutes=60
        )

        med_name = event.medication_name
        medication_stats[med_name]["total_samples"] += 1

        if temp_after and minutes_to_drop:
            temp_drop = temp_before.value - temp_after.value
            medication_stats[med_name]["successful_drops"] += 1
            medication_stats[med_name]["time_to_drop_list"].append(minutes_to_drop)
            medication_stats[med_name]["temp_drop_list"].append(temp_drop)

    result = {}
    for med_name, stats in medication_stats.items():
        total = stats["total_samples"]
        successful = stats["successful_drops"]
        
        result[med_name] = {
            "avg_time_to_drop_minutes": (
                round(sum(stats["time_to_drop_list"]) / len(stats["time_to_drop_list"]), 1)
                if stats["time_to_drop_list"] else None
            ),
            "avg_temp_drop_celsius": (
                round(sum(stats["temp_drop_list"]) / len(stats["temp_drop_list"]), 2)
                if stats["temp_drop_list"] else None
            ),
            "effectiveness_rate": round(successful / total, 2) if total > 0 else 0.0,
            "sample_count": total,
        }

    return dict(result)


def _find_closest_reading_before(
    target_time: datetime,
    sorted_times: List[datetime],
    readings_dict: Dict[datetime, TemperatureReading],
    max_minutes_before: int = 15,
) -> Optional[TemperatureReading]:
    earliest_valid = target_time - timedelta(minutes=max_minutes_before)
    
    for time in reversed(sorted_times):
        if earliest_valid <= time < target_time:
            return readings_dict[time]
    
    return None


def _find_temperature_drop_after(
    event_time: datetime,
    sorted_times: List[datetime],
    readings_dict: Dict[datetime, TemperatureReading],
    baseline_temp: float,
    window_minutes: int = 60,
    min_drop_celsius: float = 0.3,
) -> Tuple[Optional[TemperatureReading], Optional[int]]:

    window_end = event_time + timedelta(minutes=window_minutes)
    
    for time in sorted_times:
        if event_time < time <= window_end:
            reading = readings_dict[time]
            temp_drop = baseline_temp - reading.value
            
            if temp_drop >= min_drop_celsius:
                minutes = int((time - event_time).total_seconds() / 60)
                return reading, minutes
    
    return None, None


def _calculate_overall_statistics(
    readings: List[TemperatureReading],
    fever_threshold: float,
) -> Dict:
    if not readings:
        return {
            "total_episodes": 0,
            "avg_duration": None,
            "highest_temp": None,
        }

    episodes = []
    current_episode_start = None
    
    for i, reading in enumerate(readings):
        is_fever = reading.value >= fever_threshold
        
        if is_fever and current_episode_start is None:
            current_episode_start = reading.recorded_at
        elif not is_fever and current_episode_start is not None:
            episode_duration = (reading.recorded_at - current_episode_start).total_seconds() / 60
            episodes.append(episode_duration)
            current_episode_start = None

    if current_episode_start is not None and readings:
        episode_duration = (readings[-1].recorded_at - current_episode_start).total_seconds() / 60
        episodes.append(episode_duration)

    avg_duration = sum(episodes) / len(episodes) if episodes else None
    highest_temp = max(r.value for r in readings) if readings else None

    return {
        "total_episodes": len(episodes),
        "avg_duration": round(avg_duration, 1) if avg_duration else None,
        "highest_temp": round(highest_temp, 2) if highest_temp else None,
    }
