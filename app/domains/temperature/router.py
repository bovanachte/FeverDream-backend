# app/domains/temperature/router.py
from typing import List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from .schemas import TemperatureCreate, TemperatureResponse
from .crud import (
    create_temperature_reading,
    get_readings_for_child,
    get_readings_for_child_range,
)

router = APIRouter(prefix="/temperature", tags=["temperature"])


@router.post("/", response_model=TemperatureResponse)
async def create_temperature_endpoint(
    reading_in: TemperatureCreate,
    db: AsyncSession = Depends(get_db),
):
    reading = await create_temperature_reading(db, reading_in)
    return reading


@router.get("/child/{child_id}", response_model=List[TemperatureResponse])
async def list_readings_for_child_endpoint(
    child_id: int,
    db: AsyncSession = Depends(get_db),
    range_hours: int | None = Query(
        default=None,
        description="If provided, only readings from the last N hours",
    ),
    limit: int = 500,
):
    if range_hours is not None:
        readings = await get_readings_for_child_range(db, child_id, range_hours)
    else:
        readings = await get_readings_for_child(db, child_id, limit=limit)
    return readings
