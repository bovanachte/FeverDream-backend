from pydantic import BaseModel
from typing import Optional

class ParentSettingsBase(BaseModel):
    preferred_language: str = "English"
    temperature_unit: str = "C"
    summary_emails: bool = True
    push_notifications: bool = True
    email_notifications: bool = True
    quiet_hours: str = "22:00 - 07:00"
    attention_temp: float = 37.5
    fever_temp: float = 38.0
    high_fever_temp: float = 38.5
    low_temp: float = 35.0
    rapid_rise_alert: bool = True
    rapid_drop_alert: bool = False
    repeat_alerts: str = "Never"
    data_storage: str = "1 week"
    backup_to_cloud: bool = True
    use_ai_detection: bool = True
    use_data_anonymously: bool = True

class ParentSettingsCreate(ParentSettingsBase):
    pass

class ParentSettingsUpdate(BaseModel):
    preferred_language: Optional[str] = None
    temperature_unit: Optional[str] = None
    summary_emails: Optional[bool] = None
    push_notifications: Optional[bool] = None
    email_notifications: Optional[bool] = None
    quiet_hours: Optional[str] = None
    attention_temp: Optional[float] = None
    fever_temp: Optional[float] = None
    high_fever_temp: Optional[float] = None
    low_temp: Optional[float] = None
    rapid_rise_alert: Optional[bool] = None
    rapid_drop_alert: Optional[bool] = None
    repeat_alerts: Optional[str] = None
    data_storage: Optional[str] = None
    backup_to_cloud: Optional[bool] = None
    use_ai_detection: Optional[bool] = None
    use_data_anonymously: Optional[bool] = None

class ParentSettingsResponse(ParentSettingsBase):
    id: int
    parent_id: int
    class Config:
        from_attributes = True