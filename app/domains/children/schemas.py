# app/domains/children/schemas.py
from pydantic import BaseModel
from datetime import date, datetime
from typing import Optional, List

class ChildBase(BaseModel):
    name: str
    date_of_birth: date
    medical_history: Optional[str] = None   # or List[str] later

class ChildCreate(ChildBase):
    parent_id: int

class ChildUpdate(BaseModel):
    name: Optional[str] = None
    date_of_birth: Optional[date] = None
    medical_history: Optional[str] = None

class ChildResponse(ChildBase):
    id: int
    parent_id: int
    code: str
    date_created: datetime
    date_modified: datetime

    class Config:
        from_attributes = True

class ChildLinkRequest(BaseModel):
    parent_id: int
    code: str
