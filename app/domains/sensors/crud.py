# app/domains/sensors/crud.py
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from domains.sensors.models import Sensor
from domains.sensors.schemas import SensorCreate, SensorUpdate


async def create_sensor(db: AsyncSession, sensor_in: SensorCreate) -> Sensor:
    db_sensor = Sensor(**sensor_in.dict())
    db.add(db_sensor)
    await db.commit()
    await db.refresh(db_sensor)
    return db_sensor


async def get_sensor(db: AsyncSession, sensor_id: int) -> Optional[Sensor]:
    res = await db.execute(select(Sensor).where(Sensor.id == sensor_id))
    return res.scalar_one_or_none()


async def get_sensor_by_hardware_id(
    db: AsyncSession, hardware_id: str
) -> Optional[Sensor]:
    res = await db.execute(select(Sensor).where(Sensor.hardware_id == hardware_id))
    return res.scalar_one_or_none()


async def get_sensors_for_child(
    db: AsyncSession, child_id: int
) -> List[Sensor]:
    res = await db.execute(select(Sensor).where(Sensor.child_id == child_id))
    return list(res.scalars().all())


async def update_sensor(
    db: AsyncSession,
    sensor_id: int,
    sensor_in: SensorUpdate,
) -> Optional[Sensor]:
    sensor = await get_sensor(db, sensor_id)
    if not sensor:
        return None
    for field, value in sensor_in.dict(exclude_unset=True).items():
        setattr(sensor, field, value)
    await db.commit()
    await db.refresh(sensor)
    return sensor


async def delete_sensor(db: AsyncSession, sensor_id: int) -> bool:
    sensor = await get_sensor(db, sensor_id)
    if not sensor:
        return False
    await db.delete(sensor)
    await db.commit()
    return True
