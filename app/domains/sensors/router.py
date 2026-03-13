# app/domains/sensors/router.py
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from db.session import get_db
from domains.sensors.schemas import SensorCreate, SensorResponse, SensorUpdate
from domains.sensors.crud import (
    create_sensor,
    get_sensor,
    get_sensor_by_hardware_id,
    get_sensors_for_child,
    update_sensor,
    delete_sensor,
)

router = APIRouter(prefix="/sensors", tags=["sensors"])


@router.post("/", response_model=SensorResponse, status_code=status.HTTP_201_CREATED)
async def create_sensor_endpoint(
    sensor_in: SensorCreate,
    db: AsyncSession = Depends(get_db),
):
    existing = await get_sensor_by_hardware_id(db, sensor_in.hardware_id)
    if existing:
        raise HTTPException(status_code=400, detail="Sensor already registered")
    sensor = await create_sensor(db, sensor_in)
    return sensor


@router.get("/{sensor_id}", response_model=SensorResponse)
async def get_sensor_endpoint(
    sensor_id: int,
    db: AsyncSession = Depends(get_db),
):
    sensor = await get_sensor(db, sensor_id)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")
    return sensor


@router.get("/child/{child_id}", response_model=List[SensorResponse])
async def list_sensors_for_child_endpoint(
    child_id: int,
    db: AsyncSession = Depends(get_db),
):
    sensors = await get_sensors_for_child(db, child_id)
    return sensors


@router.patch("/{sensor_id}", response_model=SensorResponse)
async def update_sensor_endpoint(
    sensor_id: int,
    sensor_in: SensorUpdate,
    db: AsyncSession = Depends(get_db),
):
    sensor = await update_sensor(db, sensor_id, sensor_in)
    if not sensor:
        raise HTTPException(status_code=404, detail="Sensor not found")
    return sensor


@router.delete("/{sensor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_sensor_endpoint(
    sensor_id: int,
    db: AsyncSession = Depends(get_db),
):
    ok = await delete_sensor(db, sensor_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Sensor not found")
    return
