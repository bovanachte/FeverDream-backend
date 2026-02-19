# app/domains/sensors/schemas.py
from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class SensorBase(BaseModel):
    name: str
    hardware_id: str
    placement: Optional[str] = None
    is_active: bool = True
    child_id: Optional[int] = None


class SensorCreate(SensorBase):
    pass


class SensorUpdate(BaseModel):
    name: Optional[str] = None
    placement: Optional[str] = None
    is_active: Optional[bool] = None
    child_id: Optional[int] = None


class SensorResponse(SensorBase):
    id: int
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True
