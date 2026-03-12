from datetime import datetime, timezone
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.parents.models import ParentProfile
from app.domains.children.models import Child
from app.domains.unlinked_children.crud import (
    mark_child_as_unlinked,
    remove_unlinked_status,
)


async def delete_parent_and_handle_children(
        db: AsyncSession,
        parent_id: int,
        grace_period_days: int = 14,
) -> dict:
    
    result = await db.execute(
        select(ParentProfile)
        .options(selectinload(ParentProfile.children))
        .where(ParentProfile.id == parent_id)
    )
    parent = result.scalar_one_or_none()

    if not parent:
        return {
            "success": False,
            "message": "Parent not found",
        }

    children_ids = [child.id for child in parent.children]

    unlinked_children = []
    children_with_other_parents = []

    for child_id in children_ids:
        result = await db.execute(
            select(Child)
            .options(selectinload(Child.parents))
            .where(Child.id == child_id)
        )
        child = result.scalar_one_or_none()

        if not child:
            continue

        other_parents = [p for p in child.parents if p.id != parent_id]

        if not other_parents:
            await mark_child_as_unlinked(db, child_id, grace_period_days)
            unlinked_children.append({
                "id": child.id,
                "name": child.name,
                "code": child.code,
            })
        else:
            children_with_other_parents.append({
                "id": child.id,
                "name": child.name,
                "code": child.code,
                "remaining_parents": len(other_parents),
            })

    await db.delete(parent)
    await db.commit()

    return {
        "success": True,
        "message": f"Parent {parent.name} deleted successfully",
        "parent_id": parent_id,
        "unlinked_children": unlinked_children,
        "children_with_other_parents": children_with_other_parents,
        "grace_period_days": grace_period_days,
    }


async def check_and_restore_unlinked_children(
        db: AsyncSession,
) -> List[int]:

    from app.domains.unlinked_children.crud import get_all_unlinked_children

    unlinked_records = await get_all_unlinked_children(db)
    restored_child_ids = []

    for unlinked in unlinked_records:
        result = await db.execute(
            select(Child)
            .options(selectinload(Child.parents))
            .where(Child.id == unlinked.child_id)
        )
        child = result.scalar_one_or_none()

        if child and child.parents:
            await remove_unlinked_status(db, child.id)
            restored_child_ids.append(child.id)

    return restored_child_ids