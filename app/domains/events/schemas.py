# app/domains/events/schemas.py
from pydantic import BaseModel
from datetime import datetime
from typing import Optional, Literal


class EventBase(BaseModel):
    child_id: int
    type: Literal["medication", "seizure", "note"]
    occurred_at: datetime
    description: Optional[str] = None
    temperature: Optional[float] = None
    medication_name: Optional[str] = None
    medication_dose: Optional[str] = None
    seizure_duration_sec: Optional[int] = None


class EventCreate(EventBase):
    pass


class EventUpdate(BaseModel):
    description: Optional[str] = None
    temperature: Optional[float] = None
    medication_name: Optional[str] = None
    medication_dose: Optional[str] = None
    seizure_duration_sec: Optional[int] = None
    occurred_at: Optional[datetime] = None


class EventResponse(EventBase):
    id: int
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True
