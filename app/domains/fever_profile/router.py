# app/domains/fever_profile/router.py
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
from app.services.fever_profile_scheduler import (
    get_scheduler,
    switch_scheduler_mode,
    trigger_manual_analysis,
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


# Scheduler management endpoints
@router.get("/scheduler/status")
async def get_scheduler_status():

    scheduler = get_scheduler()

    next_run = None
    job = scheduler.scheduler.get_job("fever_profile_analysis")
    if job:
        next_run = job.next_run_time.isoformat() if job.next_run_time else None

    return {
        "is_running": scheduler._is_running,
        "mode": scheduler.mode,
        "next_run": next_run,
        "schedule": {
            "daily": "Every day at 23:59",
            "weekly": "Every Sunday at 23:59"
        }
    }


@router.post("/scheduler/switch-mode")
async def switch_scheduler_mode_endpoint(
        mode: str = Query(..., description="Mode to switch to: 'daily' or 'weekly'")
):

    if mode not in ["daily", "weekly"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mode must be 'daily' or 'weekly'"
        )

    try:
        switch_scheduler_mode(mode)
        return {
            "success": True,
            "message": f"Scheduler switched to {mode} mode",
            "mode": mode
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to switch scheduler mode: {str(e)}"
        )


@router.post("/scheduler/trigger-now")
async def trigger_scheduler_now_endpoint():
    try:
        trigger_manual_analysis()
        return {
            "success": True,
            "message": "Fever profile analysis triggered. Check logs for progress."
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to trigger analysis: {str(e)}"
        )