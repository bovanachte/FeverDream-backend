from datetime import datetime
from typing import Optional, Dict
from pydantic import BaseModel, Field

class HourlyDistribution(BaseModel):
    hour: int = Field(ge=0, le=23)  # 0–23
    frequency: float  # percentage



class MedicationEffectiveness(BaseModel):
    medication_name: str
    avg_time_to_drop_minutes: Optional[float] = None
    avg_temp_drop_celsius: Optional[float] = None
    effectiveness_rate: Optional[float] = None  # 0.0 to 1.0
    sample_count: int = 0


class FeverProfileBase(BaseModel):
    child_id: int
    peak_fever_start_hour: Optional[int] = None
    peak_fever_end_hour: Optional[int] = None
    peak_fever_frequency: Optional[float] = None
    hourly_fever_distribution: Optional[Dict[str, float]] = None
    medication_effectiveness: Optional[Dict[str, Dict]] = None
    total_fever_episodes: int = 0
    avg_fever_duration_minutes: Optional[float] = None
    highest_recorded_temp: Optional[float] = None
    last_analyzed: Optional[str] = None
    analysis_period_days: int = 30


class FeverProfileResponse(FeverProfileBase):
    id: int
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True


class FeverProfileAnalysisRequest(BaseModel):
    child_id: int
    analysis_period_days: int = 30
    min_fever_threshold: float = 38.0  # Celsius


class MedicationImpactAnalysis(BaseModel):
    medication_name: str
    event_id: int
    event_time: datetime
    temp_before: float
    temp_after: Optional[float] = None
    time_to_drop_minutes: Optional[int] = None
    temp_drop_celsius: Optional[float] = None
    was_effective: bool = False
