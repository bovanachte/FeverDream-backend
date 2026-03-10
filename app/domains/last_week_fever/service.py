from __future__ import annotations

from datetime import datetime, timedelta, timezone, date
from typing import List, Dict

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.temperature.models import TemperatureReading
from app.domains.events.models import Event

FEVER_THRESHOLD = 38.0

async def build_last_week_data(
        db: AsyncSession,
        child_id: int,
) -> List[Dict]:

    now = datetime.now(timezone.utc)
    today = now.date()
    seven_days_ago = today - timedelta(days=6)

    window_start = datetime(
        seven_days_ago.year, seven_days_ago.month, seven_days_ago.day,
        tzinfo=timezone.utc
    )
    window_end = datetime(
        today.year, today.month, today.day,
        23, 59, 59, tzinfo=timezone.utc
    )

    temp_result = await db.execute(
        select(TemperatureReading)
        .where(
            and_(
                TemperatureReading.child_id == child_id,
                TemperatureReading.recorded_at >= window_start,
                TemperatureReading.recorded_at <= window_end,
                )
        )
        .order_by(TemperatureReading.recorded_at)
    )
    readings = list(temp_result.scalars())

    event_result = await db.execute(
        select(Event)
        .where(
            and_(
                Event.child_id == child_id,
                Event.type.in_(["seizure", "medication"]),
                Event.occurred_at >= window_start,
                Event.occurred_at <= window_end,
                )
        )
        .order_by(Event.occurred_at)
    )
    events = list(event_result.scalars())

    days = []
    for offset in range(7):
        day_date: date = seven_days_ago + timedelta(days=offset)
        day_key = day_date.isoformat()

        day_start = datetime(
            day_date.year, day_date.month, day_date.day, tzinfo=timezone.utc
        )
        day_end = day_start + timedelta(days=1)

        day_readings = [
            r for r in readings
            if day_start <= r.recorded_at < day_end
        ]

        temps = [r.value for r in day_readings]
        had_fever = any(t >= FEVER_THRESHOLD for t in temps)
        max_temp = round(max(temps), 2) if temps else None
        min_temp = round(min(temps), 2) if temps else None

        day_events = [
            e for e in events
            if day_start <= e.occurred_at < day_end
        ]

        seizures = [
            {
                "event_id": e.id,
                "occurred_at": e.occurred_at.isoformat(),
                "duration_sec": e.seizure_duration_sec,
                "description": e.description,
            }
            for e in day_events if e.type == "seizure"
        ]

        medications = [
            {
                "event_id": e.id,
                "occurred_at": e.occurred_at.isoformat(),
                "name": e.medication_name,
                "dose": e.medication_dose,
            }
            for e in day_events if e.type == "medication"
        ]

        days.append({
            "date": day_key,
            "had_fever": had_fever,
            "max_temp": max_temp,
            "min_temp": min_temp,
            "seizure_count": len(seizures),
            "seizures": seizures,
            "medications": medications,
        })

    return days