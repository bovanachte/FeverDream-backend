from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.domains.parents.crud import get_parent_profile_by_userid
from app.domains.parent_settings.schemas import (
    ParentSettingsResponse,
    ParentSettingsUpdate,
)
from app.domains.parent_settings.crud import (
    create_or_get_settings,
    update_settings,
)

router = APIRouter(prefix="/parents/settings", tags=["parents"])


@router.get("/{user_id}", response_model=ParentSettingsResponse)
async def get_settings_endpoint(
        user_id: str,
        db: AsyncSession = Depends(get_db),
):
    parent = await get_parent_profile_by_userid(db, user_id)
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent not found"
        )

    settings = await create_or_get_settings(db, parent.id)
    return settings


@router.patch("/{user_id}", response_model=ParentSettingsResponse)
async def update_settings_endpoint(
        user_id: str,
        settings_in: ParentSettingsUpdate,
        db: AsyncSession = Depends(get_db),
):
    parent = await get_parent_profile_by_userid(db, user_id)
    if not parent:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent not found"
        )

    settings = await create_or_get_settings(db, parent.id)

    for field, value in settings_in.dict(exclude_unset=True).items():
        setattr(settings, field, value)

    await db.commit()
    await db.refresh(settings)
    return settings