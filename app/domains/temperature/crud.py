# app/domains/temperature/crud.py
from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from domains.temperature.models import TemperatureReading
from domains.temperature.schemas import TemperatureCreate
from datetime import datetime, timedelta, timezone


async def create_temperature_reading(
    db: AsyncSession,
    reading_in: TemperatureCreate,
    *,
    range_status: Optional[str] = None,
    status: Optional[str] = None,
) -> TemperatureReading:
    data = reading_in.dict()

    if range_status is not None:
        data["range_status"] = range_status
    if status is not None:
        data["status"] = status

    db_reading = TemperatureReading(**data)
    db.add(db_reading)
    await db.commit()
    await db.refresh(db_reading)
    return db_reading


async def get_readings_for_child(
    db: AsyncSession,
    child_id: int,
    limit: int = 500,
) -> List[TemperatureReading]:
    res = await db.execute(
        select(TemperatureReading)
        .where(TemperatureReading.child_id == child_id)
        .order_by(desc(TemperatureReading.recorded_at))
        .limit(limit)
    )
    return list(res.scalars().all())


async def get_readings_for_child_range(
    db: AsyncSession,
    child_id: int,
    range_hours: int,
) -> List[TemperatureReading]:
    since = datetime.now(timezone.utc) - timedelta(hours=range_hours)
    res = await db.execute(
        select(TemperatureReading)
        .where(
            TemperatureReading.child_id == child_id,
            TemperatureReading.recorded_at >= since,
        )
        .order_by(TemperatureReading.recorded_at)
    )
    return list(res.scalars().all())
