from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db.session import get_db
from domains.parents.schemas import (
    ParentProfileUpdate,
    ParentProfileResponse,
)
from domains.parents.crud import (
    create_parent_profile,
    get_parent_profile_by_userid,
)
from domains.parents.models import ParentProfile
from domains.parents.deletion_service import delete_parent_and_handle_children
from domains.unlinked_children.crud import get_all_unlinked_children
from domains.unlinked_children.schemas import UnlinkedChildResponse

router = APIRouter(prefix="/parents", tags=["parents"])


class FcmTokenBody(BaseModel):
    fcm_token: str

@router.get("/profile/{user_id}", response_model=ParentProfileResponse)
async def read_profile(
        user_id: str,
        db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ParentProfile)
        .options(selectinload(ParentProfile.children))
        .where(ParentProfile.user_id == user_id)
    )
    profile: Optional[ParentProfile] = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    return profile


@router.get("/{parent_id}", response_model=ParentProfileResponse)
async def get_parent_profile_by_id_endpoint(
        parent_id: int,
        db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ParentProfile)
        .options(selectinload(ParentProfile.children))
        .where(ParentProfile.id == parent_id)
    )
    profile: Optional[ParentProfile] = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    return profile


@router.put("/{user_id}/fcm-token", status_code=status.HTTP_204_NO_CONTENT)
async def register_fcm_token(
        user_id: str,
        body: FcmTokenBody,
        db: AsyncSession = Depends(get_db),
):
    profile = await get_parent_profile_by_userid(db, user_id)
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")
    profile.fcm_token = body.fcm_token
    await db.commit()


@router.patch("/{parent_id}", response_model=ParentProfileResponse)
async def update_parent_profile_endpoint(
        parent_id: int,
        profile_in: ParentProfileUpdate,
        db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ParentProfile)
        .options(selectinload(ParentProfile.children))
        .where(ParentProfile.id == parent_id)
    )
    profile: Optional[ParentProfile] = result.scalar_one_or_none()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parent not found")

    for field, value in profile_in.dict(exclude_unset=True).items():
        setattr(profile, field, value)

    await db.commit()
    await db.refresh(profile)
    return profile


@router.delete("/{parent_id}", status_code=status.HTTP_200_OK)
async def delete_parent_endpoint(
        parent_id: int,
        grace_period_days: int = 14,
        db: AsyncSession = Depends(get_db),
):
    result = await delete_parent_and_handle_children(
        db,
        parent_id=parent_id,
        grace_period_days=grace_period_days,
    )
    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=result["message"],
        )
    return result


@router.get("/unlinked-children/list", response_model=list[UnlinkedChildResponse])
async def list_unlinked_children_endpoint(
        db: AsyncSession = Depends(get_db),
):
    unlinked = await get_all_unlinked_children(db)
    return [
        UnlinkedChildResponse(
            id=u.id,
            child_id=u.child_id,
            unlinked_at=u.unlinked_at,
            deletion_scheduled_at=u.deletion_scheduled_at,
            days_until_deletion=u.days_until_deletion,
            child_name=u.child.name if u.child else None,
        )
        for u in unlinked
    ]


@router.delete("/{parent_id}/children/{child_id}", status_code=status.HTTP_200_OK)
async def unlink_child_from_parent_endpoint(
        parent_id: int,
        child_id: int,
        grace_period_days: int = 14,
        db: AsyncSession = Depends(get_db),
):
    from domains.children.crud import unlink_child_from_parent_db

    result = await unlink_child_from_parent_db(
        db,
        child_id=child_id,
        parent_id=parent_id,
        grace_period_days=grace_period_days
    )

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Child or parent not found, or they are not linked"
        )

    return result