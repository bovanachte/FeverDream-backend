from __future__ import annotations

from datetime import datetime, timedelta, timezone, date
from typing import Dict

from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.temperature.models import TemperatureReading
from app.domains.events.models import Event

FEVER_THRESHOLD = 38.0


async def build_last_week_data(db: AsyncSession, child_id: int) -> Dict:
    now = datetime.now(timezone.utc)
    today = now.date()
    window_start = datetime(
        (today - timedelta(days=6)).year,
        (today - timedelta(days=6)).month,
        (today - timedelta(days=6)).day,
        tzinfo=timezone.utc,
    )
    window_end = datetime(today.year, today.month, today.day, 23, 59, 59, tzinfo=timezone.utc)

    temp_result = await db.execute(
        select(TemperatureReading)
        .where(
            and_(
                TemperatureReading.child_id == child_id,
                TemperatureReading.recorded_at >= window_start,
                TemperatureReading.recorded_at <= window_end,
                )
        )
    )
    readings = list(temp_result.scalars())

    fever_days: set[date] = set()
    temps = []
    for r in readings:
        temps.append(r.value)
        if r.value >= FEVER_THRESHOLD:
            fever_days.add(r.recorded_at.date())

    event_result = await db.execute(
        select(Event.type, func.count(Event.id))
        .where(
            and_(
                Event.child_id == child_id,
                Event.type.in_(["seizure", "medication"]),
                Event.occurred_at >= window_start,
                Event.occurred_at <= window_end,
                )
        )
        .group_by(Event.type)
    )
    counts = {row[0]: row[1] for row in event_result.fetchall()}

    return {
        "fever_day_count": len(fever_days),
        "max_temp": round(max(temps), 2) if temps else None,
        "min_temp": round(min(temps), 2) if temps else None,
        "seizure_count": counts.get("seizure", 0),
        "medication_count": counts.get("medication", 0),
    }