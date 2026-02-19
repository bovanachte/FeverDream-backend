# app/domains/temperature/schemas.py
from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class TemperatureBase(BaseModel):
    child_id: int
    sensor_id: Optional[int] = None
    value: float
    status: Optional[str] = None
    recorded_at: datetime


class TemperatureCreate(TemperatureBase):
    pass


class TemperatureResponse(TemperatureBase):
    id: int
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True
