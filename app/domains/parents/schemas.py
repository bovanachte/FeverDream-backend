from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime

class ParentProfileBase(BaseModel):
    name: str
    phone: Optional[str] = None
    preferred_language: str = "English"
    temperature_unit: str = "°C"
    summary_emails: bool = True
    push_notifications: bool = True
    email_notifications: bool = True
    quiet_hours: str = "22:00 - 07:00"
    about_me: Optional[str] = None

class ParentProfileCreate(ParentProfileBase):
    user_id: str
    user_email: EmailStr

class ParentProfileResponse(ParentProfileBase):
    id: int
    user_id: str
    user_email: EmailStr
    date_created: datetime

    class Config:
        from_attributes = True
