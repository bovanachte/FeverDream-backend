from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from domains.children.schemas import ChildCreate, ChildUpdate, ChildLinkRequest
from domains.children.models import Child
from domains.parents.models import ParentProfile


async def create_child_db(db: AsyncSession, child_in: ChildCreate) -> Child:
    db_child = Child(
        name=child_in.name,
        date_of_birth=child_in.date_of_birth,
        medical_history=child_in.medical_history,
    )
    db.add(db_child)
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

    from domains.unlinked_children.crud import remove_unlinked_status
    await remove_unlinked_status(db, child.id)

    await db.commit()
    await db.refresh(child)
    return child

async def unlink_child_from_parent_db(
        db: AsyncSession,
        child_id: int,
        parent_id: int,
        grace_period_days: int = 14,
) -> Optional[dict]:
    result = await db.execute(
        select(Child)
        .options(selectinload(Child.parents))
        .where(Child.id == child_id)
    )
    child = result.scalar_one_or_none()
    if not child:
        return None

    res = await db.execute(
        select(ParentProfile).where(ParentProfile.id == parent_id)
    )
    parent = res.scalar_one_or_none()
    if not parent:
        return None

    if parent not in child.parents:
        return None

    child.parents.remove(parent)
    await db.commit()
    await db.refresh(child)

    if not child.parents:
        from domains.unlinked_children.crud import mark_child_as_unlinked
        await mark_child_as_unlinked(db, child_id, grace_period_days)

        return {
            "child_id": child_id,
            "parent_id": parent_id,
            "status": "unlinked",
            "message": f"Child {child.name} has been unlinked and will be deleted in {grace_period_days} days if not re-linked",
            "grace_period_days": grace_period_days,
        }
    else:
        from domains.unlinked_children.crud import remove_unlinked_status
        await remove_unlinked_status(db, child_id)

        return {
            "child_id": child_id,
            "parent_id": parent_id,
            "status": "still_linked",
            "message": f"Child {child.name} has been unlinked from this parent but remains linked to {len(child.parents)} other parent(s)",
            "remaining_parents": len(child.parents),
        }