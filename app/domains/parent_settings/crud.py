from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.domains.parent_settings.models import ParentSettings
from app.domains.parent_settings.schemas import ParentSettingsUpdate
from app.domains.parents.models import ParentProfile


async def create_or_get_settings(
        db: AsyncSession,
        parent_id: int,
) -> ParentSettings:
    result = await db.execute(
        select(ParentSettings).where(ParentSettings.parent_id == parent_id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        return existing

    settings = ParentSettings(parent_id=parent_id)
    db.add(settings)
    await db.commit()
    await db.refresh(settings)
    return settings


async def get_settings_by_user_id(
        db: AsyncSession,
        user_id: str,
) -> ParentSettings | None:
    result = await db.execute(
        select(ParentSettings)
        .join(ParentProfile)
        .where(ParentProfile.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def update_settings(
        db: AsyncSession,
        parent_id: int,
        settings_in: ParentSettingsUpdate,
) -> ParentSettings | None:
    settings = await db.execute(
        select(ParentSettings).where(ParentSettings.parent_id == parent_id)
    )
    settings = settings.scalar_one_or_none()

    if not settings:
        return None

    for field, value in settings_in.dict(exclude_unset=True).items():
        setattr(settings, field, value)

    await db.commit()
    await db.refresh(settings)
    return settings