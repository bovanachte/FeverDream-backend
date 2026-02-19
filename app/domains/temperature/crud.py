# app/domains/temperature/crud.py
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from .models import TemperatureReading
from .schemas import TemperatureCreate


async def create_temperature_reading(
    db: AsyncSession, reading_in: TemperatureCreate
) -> TemperatureReading:
    db_reading = TemperatureReading(**reading_in.dict())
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

from datetime import datetime, timedelta

async def get_readings_for_child_range(
    db: AsyncSession,
    child_id: int,
    range_hours: int,
) -> List[TemperatureReading]:
    since = datetime.utcnow() - timedelta(hours=range_hours)
    res = await db.execute(
        select(TemperatureReading)
        .where(
            TemperatureReading.child_id == child_id,
            TemperatureReading.recorded_at >= since,
        )
        .order_by(TemperatureReading.recorded_at)
    )
    return list(res.scalars().all())
