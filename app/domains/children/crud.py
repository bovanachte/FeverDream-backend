# app/domains/children/crud.py
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from .schemas import ChildCreate, ChildUpdate
from sqlalchemy import select
from .models import Child
from .schemas import ChildLinkRequest
async def create_child(db: AsyncSession, child_in: ChildCreate) -> Child:
    db_child = Child(
        parent_id=child_in.parent_id,
        name=child_in.name,
        date_of_birth=child_in.date_of_birth,
        medical_history=child_in.medical_history,
        code=f"CHILD-{child_in.parent_id}-{child_in.name[:3].upper()}",  # naive
    )
    db.add(db_child)
    await db.commit()
    await db.refresh(db_child)
    return db_child

async def get_child(db: AsyncSession, child_id: int) -> Optional[Child]:
    res = await db.execute(select(Child).where(Child.id == child_id))
    return res.scalar_one_or_none()

async def get_children_for_parent(db: AsyncSession, parent_id: int) -> List[Child]:
    res = await db.execute(select(Child).where(Child.parent_id == parent_id))
    return list(res.scalars().all())

async def update_child(db: AsyncSession, child_id: int, child_in: ChildUpdate) -> Optional[Child]:
    child = await get_child(db, child_id)
    if not child:
        return None
    for field, value in child_in.dict(exclude_unset=True).items():
        setattr(child, field, value)
    await db.commit()
    await db.refresh(child)
    return child

async def get_child_by_code(db: AsyncSession, code: str) -> Child | None:
    res = await db.execute(select(Child).where(Child.code == code))
    return res.scalar_one_or_none()

async def link_child_to_parent(db: AsyncSession, link_in: ChildLinkRequest) -> Child | None:
    child = await get_child_by_code(db, link_in.code)
    if not child:
        return None
    child.parent_id = link_in.parent_id
    await db.commit()
    await db.refresh(child)
    return child
