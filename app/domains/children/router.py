from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db.session import get_db
from domains.children.schemas import ChildCreate, ChildUpdate, ChildLinkRequest, ChildResponse
from domains.children.models import Child
from domains.children.crud import (
    create_child_db,
    get_child_db,
    get_children_for_parent_db,
    update_child_db,
    link_child_to_parent_db,
)

router = APIRouter(prefix="/children", tags=["children"])


@router.post("", response_model=ChildResponse, status_code=status.HTTP_201_CREATED)
async def create_child_endpoint(
    child_in: ChildCreate,
    db: AsyncSession = Depends(get_db),
):
    child = await create_child_db(db, child_in)
    # make sure parents are loaded if ChildResponse includes them
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))
        .where(Child.id == child.id)
    )
    child = result.scalar_one()
    return child


@router.get("/{child_id}", response_model=ChildResponse)
async def get_child_endpoint(
    child_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))
        .where(Child.id == child_id)
    )
    child: Optional[Child] = result.scalar_one_or_none()
    if not child:
        raise HTTPException(status_code=404, detail="Child not found")
    return child


@router.get("/parents/{parent_id}/children", response_model=List[ChildResponse])
async def list_children_for_parent(
    parent_id: int,
    db: AsyncSession = Depends(get_db),
):
    # crud function already joins to ParentProfile and selectinloads parents
    children = await get_children_for_parent_db(db, parent_id)
    return children


@router.patch("/{child_id}", response_model=ChildResponse)
async def update_child_endpoint(
    child_id: int,
    child_in: ChildUpdate,
    db: AsyncSession = Depends(get_db),
):
    child = await update_child_db(db, child_id, child_in)
    if not child:
        raise HTTPException(status_code=404, detail="Child not found")

    # reload with parents for safe serialization
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))
        .where(Child.id == child.id)
    )
    child = result.scalar_one()
    return child


@router.post("/link", response_model=ChildResponse)
async def link_child_endpoint(
    link_in: ChildLinkRequest,
    db: AsyncSession = Depends(get_db),
):
    child = await link_child_to_parent_db(db, link_in)
    if not child:
        raise HTTPException(status_code=404, detail="Child with this code not found")

    # reload with parents to avoid lazy-load in response
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))
        .where(Child.id == child.id)
    )
    child = result.scalar_one()
    return child
