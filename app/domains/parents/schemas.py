from pydantic import BaseModel, EmailStr
from typing import List, Optional

class ChildSummary(BaseModel):
    id: int
    name: str
    code: str

    class Config:
        from_attributes = True

class ParentProfileBase(BaseModel):
    name: str
    phone: Optional[str] = None
    preferred_language: str = "English"
    temperature_unit: str = "C"
    summary_emails: bool = True
    push_notifications: bool = True
    email_notifications: bool = True
    quiet_hours: str = "22:00 - 07:00"
    about_me: Optional[str] = None

class ParentProfileCreate(ParentProfileBase):
    user_id: str
    user_email: EmailStr

class ParentProfileUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    preferred_language: Optional[str] = None
    temperature_unit: Optional[str] = None
    summary_emails: Optional[bool] = None
    push_notifications: Optional[bool] = None
    email_notifications: Optional[bool] = None
    quiet_hours: Optional[str] = None
    about_me: Optional[str] = None

class ParentProfileResponse(ParentProfileBase):
    id: int
    user_id: str
    user_email: EmailStr
    children: List[ChildSummary] = []

    class Config:
        from_attributes = True
