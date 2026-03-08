from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.domains.fever_profile.schemas import (
    FeverProfileResponse,
    FeverProfileAnalysisRequest,
)
from app.domains.fever_profile.crud import (
    get_fever_profile,
    update_fever_profile_analysis,
    delete_fever_profile,
)

router = APIRouter(prefix="/fever-profile", tags=["fever-profile"])


@router.get("/child/{child_id}", response_model=FeverProfileResponse)
async def get_fever_profile_endpoint(
    child_id: int,
    db: AsyncSession = Depends(get_db),
):

    profile = await get_fever_profile(db, child_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fever profile not found for this child. Run analysis first.",
        )
    return profile


@router.post("/analyze", response_model=FeverProfileResponse)
async def analyze_fever_profile_endpoint(
    analysis_request: FeverProfileAnalysisRequest,
    db: AsyncSession = Depends(get_db),
):

    profile = await update_fever_profile_analysis(
        db,
        child_id=analysis_request.child_id,
        analysis_period_days=analysis_request.analysis_period_days,
        min_fever_threshold=analysis_request.min_fever_threshold,
    )
    return profile


@router.post("/child/{child_id}/refresh", response_model=FeverProfileResponse)
async def refresh_fever_profile_endpoint(
    child_id: int,
    analysis_period_days: int = Query(default=30, ge=1, le=365),
    min_fever_threshold: float = Query(default=38.0, ge=35.0, le=42.0),
    db: AsyncSession = Depends(get_db),
):

    profile = await update_fever_profile_analysis(
        db,
        child_id=child_id,
        analysis_period_days=analysis_period_days,
        min_fever_threshold=min_fever_threshold,
    )
    return profile


@router.delete("/child/{child_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_fever_profile_endpoint(
    child_id: int,
    db: AsyncSession = Depends(get_db),
):

    success = await delete_fever_profile(db, child_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fever profile not found",
        )
    return
