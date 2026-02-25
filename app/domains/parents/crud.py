from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.parents.models import ParentProfile
from app.domains.parents.schemas import ParentProfileCreate

async def create_parent_profile(
    db: AsyncSession,
    profile_in: ParentProfileCreate,
) -> ParentProfile:
    db_profile = ParentProfile(**profile_in.dict())
    db.add(db_profile)
    await db.commit()
    result = await db.execute(
        select(ParentProfile)
        .options(selectinload(ParentProfile.children))
        .where(ParentProfile.id == db_profile.id)
    )
    return result.scalar_one()

async def get_parent_profile_by_userid(
    db: AsyncSession,
    userid: str,
) -> ParentProfile | None:
    result = await db.execute(
        select(ParentProfile).where(ParentProfile.user_id == userid)
    )
    return result.scalar_one_or_none()
