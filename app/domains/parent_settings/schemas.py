from pydantic import BaseModel
from typing import Optional


class ParentSettingsBase(BaseModel):
    attention_temp: float = 37.5
    fever_temp: float = 38.0
    high_fever_temp: float = 38.5
    low_temp: float = 35.0
    rapid_rise_alert: bool = True
    rapid_drop_alert: bool = False
    repeat_alerts: str = "Never"
    quiet_hours: str = "22:00 - 07:00"
    data_storage: str = "1 week"
    backup_to_cloud: bool = True
    use_ai_detection: bool = True
    use_data_anonymously: bool = True


class ParentSettingsCreate(ParentSettingsBase):
    pass


class ParentSettingsUpdate(BaseModel):
    attention_temp: Optional[float] = None
    fever_temp: Optional[float] = None
    high_fever_temp: Optional[float] = None
    low_temp: Optional[float] = None
    rapid_rise_alert: Optional[bool] = None
    rapid_drop_alert: Optional[bool] = None
    repeat_alerts: Optional[str] = None
    quiet_hours: Optional[str] = None
    data_storage: Optional[str] = None
    backup_to_cloud: Optional[bool] = None
    use_ai_detection: Optional[bool] = None
    use_data_anonymously: Optional[bool] = None


class ParentSettingsResponse(ParentSettingsBase):
    id: int
    parent_id: int

    class Config:
        from_attributes = True