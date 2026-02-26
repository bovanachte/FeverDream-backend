# app/domains/temperature/service.py

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.temperature.models import TemperatureReading
from app.domains.children.models import Child
from app.domains.parents.models import ParentProfile

def classify_range(value: float) -> str:
    if value < 36.0:
        return "hypothermia"
    if 36.0 <= value < 36.5:
        return "low"
    if 36.5 <= value < 38.0:
        return "normal"
    if 38.0 <= value < 39.0:
        return "fever"
    return "high fever"  # >= 39.0

def _rate_c_per_hour(
    v1: float,
    t1: datetime,
    v2: float,
    t2: datetime,
) -> Optional[float]:
    dt_hours = (t2 - t1).total_seconds() / 3600.0
    if dt_hours <= 0:
        return None
    return (v2 - v1) / dt_hours


def classify_trend(readings: list[TemperatureReading]) -> Optional[str]:
    if len(readings) < 3:
        return None

    first = readings[0]
    last = readings[-1]
    prev = readings[-2]

    global_rate = _rate_c_per_hour(
        first.value,
        first.recorded_at,
        last.value,
        last.recorded_at,
    )
    last_rate = _rate_c_per_hour(
        prev.value,
        prev.recorded_at,
        last.value,
        last.recorded_at,
    )

    if global_rate is None or last_rate is None:
        return None

    if last_rate >= 2.0:
        return "rapidly rising"
    if last_rate <= -2.0:
        return "rapidly dropping"

    if global_rate >= 1.0:
        return "rapidly rising"
    if 0.3 <= global_rate < 1.0:
        return "rising slowly"
    if -0.3 < global_rate < 0.3:
        return "stable"
    if global_rate <= -1.0:
        return "rapidly dropping"
    if -1.0 < global_rate <= -0.3:
        return "dropping slowly"

    return "stable"

async def process_new_reading(
    db: AsyncSession,
    *,
    child_id: int,
    sensor_id: Optional[int],
    value: float,
    window_minutes: int = 60,
) -> Tuple[TemperatureReading, bool, str, Optional[str]]:
    now = datetime.utcnow()
    window_start = now - timedelta(minutes=window_minutes)

    result = await db.execute(
        select(TemperatureReading)
        .where(
            TemperatureReading.child_id == child_id,
            TemperatureReading.recorded_at >= window_start,
        )
        .order_by(TemperatureReading.recorded_at)
    )
    previous = list(result.scalars())

    temp_list = previous + [
        TemperatureReading(
            child_id=child_id,
            sensor_id=sensor_id,
            value=value,
            recorded_at=now,
        )
    ]

    trend_status = classify_trend(temp_list)
    range_status = classify_range(value)

    if trend_status:
        combined_status = f"{range_status}, {trend_status}"
    else:
        combined_status = range_status

    new_row = TemperatureReading(
        child_id=child_id,
        sensor_id=sensor_id,
        value=value,
        status=combined_status,
        recorded_at=now,
    )
    db.add(new_row)
    await db.commit()
    await db.refresh(new_row)

    should_alert = (
        range_status in {"hypothermia", "fever", "high fever"}
        or trend_status in {"rapidly rising", "rapidly dropping"}
    )

    return new_row, should_alert, range_status, trend_status
