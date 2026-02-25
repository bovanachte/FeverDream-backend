# app/domains/children/crud.py

from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .schemas import ChildCreate, ChildUpdate, ChildLinkRequest
from .models import Child
from app.domains.parents.models import ParentProfile


async def create_child_db(db: AsyncSession, child_in: ChildCreate) -> Child:
    db_child = Child(
        name=child_in.name,
        date_of_birth=child_in.date_of_birth,
        medical_history=child_in.medical_history,
    )
    db.add(db_child)
    # Flush to get the auto-generated id
    await db.flush()

    # Generate code: CHILD-{id}-{first 3 letters of name in uppercase}
    prefix = child_in.name.strip()[:3].upper()
    db_child.code = f"CHILD-{db_child.id}-{prefix}"

    await db.commit()
    await db.refresh(db_child)

    # Link parent(s) if provided
    if child_in.parent_ids:
        # Reload the child with parents eagerly loaded to avoid async lazy-load
        result = await db.execute(
            select(Child)
            .options(selectinload(Child.parents))
            .where(Child.id == db_child.id)
        )
        db_child = result.scalar_one()

        parent_result = await db.execute(
            select(ParentProfile).where(ParentProfile.id.in_(child_in.parent_ids))
        )
        for parent in parent_result.scalars().all():
            if parent not in db_child.parents:
                db_child.parents.append(parent)

        await db.commit()
        await db.refresh(db_child)

    return db_child


async def get_child_db(db: AsyncSession, child_id: int) -> Optional[Child]:
    res = await db.execute(select(Child).where(Child.id == child_id))
    return res.scalar_one_or_none()


async def get_children_for_parent_db(db: AsyncSession, parent_id: int) -> List[Child]:
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))  # eager load parents
        .join(Child.parents)
        .where(ParentProfile.id == parent_id)
    )
    return list(result.scalars().all())


async def update_child_db(
    db: AsyncSession,
    child_id: int,
    child_in: ChildUpdate,
) -> Optional[Child]:
    child = await get_child_db(db, child_id)
    if not child:
        return None

    for field, value in child_in.dict(exclude_unset=True).items():
        setattr(child, field, value)

    await db.commit()
    await db.refresh(child)
    return child


async def get_child_by_code_db(db: AsyncSession, code: str) -> Optional[Child]:
    res = await db.execute(select(Child).where(Child.code == code))
    return res.scalar_one_or_none()


async def link_child_to_parent_db(
    db: AsyncSession,
    link_in: ChildLinkRequest,
) -> Optional[Child]:
    # Find child by code with parents eagerly loaded
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))
        .where(Child.code == link_in.code)
    )
    child = result.scalar_one_or_none()
    if not child:
        return None

    # Find parent by id
    res = await db.execute(
        select(ParentProfile).where(ParentProfile.id == link_in.parent_id)
    )
    parent = res.scalar_one_or_none()
    if not parent:
        return None

    if parent not in child.parents:
        child.parents.append(parent)

    await db.commit()
    await db.refresh(child)
    return child
