from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.domains.last_week_fever.crud import (
    get_last_week_fever,
    refresh_last_week_fever,
)
from app.domains.last_week_fever.schemas import LastWeekFeverResponse

router = APIRouter(prefix="/last-week-fever", tags=["last-week-fever"])


@router.get("/child/{child_id}", response_model=LastWeekFeverResponse)
async def get_last_week_fever_endpoint(
        child_id: int,
        db: AsyncSession = Depends(get_db),
):
    record = await get_last_week_fever(db, child_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No last-week fever data found for this child. Trigger a refresh first.",
        )
    return record


@router.post("/child/{child_id}/refresh", response_model=LastWeekFeverResponse)
async def refresh_last_week_fever_endpoint(
        child_id: int,
        db: AsyncSession = Depends(get_db),
):
    record = await refresh_last_week_fever(db, child_id)
    return record