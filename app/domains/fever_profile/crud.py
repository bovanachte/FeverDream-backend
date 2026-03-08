from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.domains.fever_profile.models import FeverProfile
from app.domains.fever_profile.service import analyze_fever_profile


async def get_or_create_fever_profile(
    db: AsyncSession,
    child_id: int,
) -> FeverProfile:
    result = await db.execute(
        select(FeverProfile).where(FeverProfile.child_id == child_id)
    )
    profile = result.scalar_one_or_none()

    if profile:
        return profile

    profile = FeverProfile(child_id=child_id)
    db.add(profile)
    await db.commit()
    await db.refresh(profile)
    return profile


async def get_fever_profile(
    db: AsyncSession,
    child_id: int,
) -> Optional[FeverProfile]:
    result = await db.execute(
        select(FeverProfile).where(FeverProfile.child_id == child_id)
    )
    return result.scalar_one_or_none()


async def update_fever_profile_analysis(
    db: AsyncSession,
    child_id: int,
    analysis_period_days: int = 30,
    min_fever_threshold: float = 38.0,
) -> FeverProfile:

    profile = await get_or_create_fever_profile(db, child_id)

    analysis_result = await analyze_fever_profile(
        db,
        child_id=child_id,
        analysis_period_days=analysis_period_days,
        min_fever_threshold=min_fever_threshold,
    )

    profile.peak_fever_start_hour = analysis_result["peak_fever_start_hour"]
    profile.peak_fever_end_hour = analysis_result["peak_fever_end_hour"]
    profile.peak_fever_frequency = analysis_result["peak_fever_frequency"]
    profile.hourly_fever_distribution = analysis_result["hourly_fever_distribution"]
    profile.medication_effectiveness = analysis_result["medication_effectiveness"]
    profile.total_fever_episodes = analysis_result["total_fever_episodes"]
    profile.avg_fever_duration_minutes = analysis_result["avg_fever_duration_minutes"]
    profile.highest_recorded_temp = analysis_result["highest_recorded_temp"]
    profile.last_analyzed = analysis_result["last_analyzed"]
    profile.analysis_period_days = analysis_result["analysis_period_days"]

    await db.commit()
    await db.refresh(profile)
    return profile


async def delete_fever_profile(
    db: AsyncSession,
    child_id: int,
) -> bool:
    profile = await get_fever_profile(db, child_id)
    if not profile:
        return False

    await db.delete(profile)
    await db.commit()
    return True
