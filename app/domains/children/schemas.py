# app/domains/children/schemas.py
from pydantic import BaseModel
from datetime import date
from typing import List, Optional

class ChildBase(BaseModel):
    name: str
    date_of_birth: date
    medical_history: Optional[str] = None

class ChildCreate(ChildBase):
    # optionally accept a list of parent_ids when creating
    parent_ids: List[int] = []

class ChildUpdate(BaseModel):
    name: Optional[str] = None
    date_of_birth: Optional[date] = None
    medical_history: Optional[str] = None

class ChildLinkRequest(BaseModel):
    child_id: int
    parent_id: int

class ParentSummary(BaseModel):
    id: int
    name: str

    class Config:
        from_attributes = True

class ChildResponse(ChildBase):
    id: int
    code: str
    parents: List[ParentSummary] = []

    class Config:
        from_attributes = True
