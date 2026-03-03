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
from .service import process_new_reading  # <-- important


router = APIRouter(prefix="/temperature", tags=["temperature"])


@router.post("/", response_model=TemperatureResponse)
async def create_temperature_endpoint(
    reading_in: TemperatureCreate,
    db: AsyncSession = Depends(get_db),
):
    should_alert, range_status, trend_status = await process_new_reading(
        db,
        child_id=reading_in.child_id,
        sensor_id=reading_in.sensor_id,
        value=reading_in.value,
        # window_minutes=60,  # optional override
    )

    combined_status: str | None = None
    if trend_status is not None:
        combined_status = trend_status
    elif range_status is not None:
        combined_status = range_status

    reading = await create_temperature_reading(
        db,
        reading_in,
        status=combined_status,
    )

    #  trigger notifications if should_alert is True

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
