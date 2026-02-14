from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.domains.parents.schemas import ParentProfileCreate, ParentProfileResponse
from app.domains.parents.crud import create_parent_profile, get_parent_profile_by_user_id

router = APIRouter(prefix="/parents", tags=["parents"])

@router.post("/profile", response_model=ParentProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_profile(
    profile_in: ParentProfileCreate,
    db: AsyncSession = Depends(get_db)
):
    # Check if exists
    existing = await get_parent_profile_by_user_id(db, profile_in.user_id)
    if existing:
        raise HTTPException(status_code=400, detail="Profile already exists")
    profile = await create_parent_profile(db, profile_in)
    return profile

@router.get("/profile/{user_id}", response_model=ParentProfileResponse)
async def read_profile(user_id: str, db: AsyncSession = Depends(get_db)):
    profile = await get_parent_profile_by_user_id(db, user_id)
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile
