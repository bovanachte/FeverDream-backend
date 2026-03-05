# app/domains/parents/router.py

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.domains.parents.schemas import (
    ParentProfileCreate,
    ParentProfileUpdate,
    ParentProfileResponse,
)
from app.domains.parents.crud import (
    create_parent_profile,
    get_parent_profile_by_userid,
)
from app.domains.parents.models import ParentProfile

router = APIRouter(prefix="/parents", tags=["parents"])


class FcmTokenBody(BaseModel):
    fcm_token: str


@router.post("/", response_model=ParentProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_parent_profile_endpoint(
    profile_in: ParentProfileCreate,
    db: AsyncSession = Depends(get_db),
):
    existing = await get_parent_profile_by_userid(db, profile_in.user_id)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parent profile already exists for this user",
        )
    profile = await create_parent_profile(db, profile_in)
    return profile


# GET /parents/profile/{user_id}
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


# GET /parents/{parent_id}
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

    update_data = profile_in.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(profile, field, value)

    await db.commit()
    await db.refresh(profile)
    return profile
