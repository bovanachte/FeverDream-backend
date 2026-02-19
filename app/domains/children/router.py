# app/domains/children/router.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from .schemas import ChildCreate, ChildUpdate
from .crud import create_child, get_child, get_children_for_parent, update_child
from .schemas import ChildLinkRequest, ChildResponse
from .crud import link_child_to_parent
router = APIRouter(prefix="/children", tags=["children"])


@router.post("/", response_model=ChildResponse, status_code=status.HTTP_201_CREATED)
async def create_child_endpoint(
    child_in: ChildCreate,
    db: AsyncSession = Depends(get_db),
):
    child = await create_child(db, child_in)
    return child


@router.get("/{child_id}", response_model=ChildResponse)
async def get_child_endpoint(child_id: int, db: AsyncSession = Depends(get_db)):
    child = await get_child(db, child_id)
    if not child:
        raise HTTPException(status_code=404, detail="Child not found")
    return child


@router.get("/parents/{parent_id}/children", response_model=list[ChildResponse])
async def list_children_for_parent(parent_id: int, db: AsyncSession = Depends(get_db)):
    children = await get_children_for_parent(db, parent_id)
    return children


@router.patch("/{child_id}", response_model=ChildResponse)
async def update_child_endpoint(
    child_id: int,
    child_in: ChildUpdate,
    db: AsyncSession = Depends(get_db),
):
    child = await update_child(db, child_id, child_in)
    if not child:
        raise HTTPException(status_code=404, detail="Child not found")
    return child

@router.post("/link", response_model=ChildResponse)
async def link_child_endpoint(
    link_in: ChildLinkRequest,
    db: AsyncSession = Depends(get_db),
):
    child = await link_child_to_parent(db, link_in)
    if not child:
        raise HTTPException(status_code=404, detail="Child with this code not found")
    return child
