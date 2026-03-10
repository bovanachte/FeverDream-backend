from pydantic import BaseModel
from datetime import datetime
from typing import List, Optional


class SeizureSummary(BaseModel):
    event_id: int
    occurred_at: str
    duration_sec: Optional[int] = None
    description: Optional[str] = None


class MedicationSummary(BaseModel):
    event_id: int
    occurred_at: str
    name: Optional[str] = None
    dose: Optional[str] = None


class FeverDaySummary(BaseModel):
    date: str
    had_fever: bool
    max_temp: Optional[float] = None
    min_temp: Optional[float] = None
    seizure_count: int = 0
    seizures: List[SeizureSummary] = []
    medications: List[MedicationSummary] = []


class LastWeekFeverResponse(BaseModel):
    id: int
    child_id: int
    fever_days: Optional[List[FeverDaySummary]] = []
    last_updated: Optional[str] = None
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True