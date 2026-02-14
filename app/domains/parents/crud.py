from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.domains.parents.models import ParentProfile
from app.domains.parents.schemas import ParentProfileCreate

async def create_parent_profile(db: AsyncSession, profile_in: ParentProfileCreate) -> ParentProfile:
    db_profile = ParentProfile(**profile_in.dict())
    db.add(db_profile)
    await db.commit()
    await db.refresh(db_profile)
    return db_profile

async def get_parent_profile_by_user_id(db: AsyncSession, user_id: str) -> ParentProfile:
    result = await db.execute(select(ParentProfile).where(ParentProfile.user_id == user_id))
    return result.scalar_one_or_none()
