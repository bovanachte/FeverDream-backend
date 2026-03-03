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
    about_me: Optional[str] = None

class ParentProfileCreate(ParentProfileBase):
    user_id: str
    user_email: EmailStr

class ParentProfileUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    about_me: Optional[str] = None

class ParentProfileResponse(ParentProfileBase):
    id: int
    user_id: str
    user_email: EmailStr
    children: List[ChildSummary] = []

    class Config:
        from_attributes = True