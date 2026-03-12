from pydantic import BaseModel
from datetime import datetime


class UnlinkedChildResponse(BaseModel):
    id: int
    child_id: int
    unlinked_at: datetime
    deletion_scheduled_at: datetime
    days_until_deletion: int
    child_name: str | None = None

    class Config:
        from_attributes = True