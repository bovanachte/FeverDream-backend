from pydantic import BaseModel
from datetime import datetime
from typing import Optional


class LastWeekFeverResponse(BaseModel):
    id: int
    child_id: int
    fever_day_count: int = 0
    max_temp: Optional[float] = None
    min_temp: Optional[float] = None
    seizure_count: int = 0
    medication_count: int = 0
    last_updated: Optional[str] = None
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True