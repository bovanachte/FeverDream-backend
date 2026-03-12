from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.unlinked_children.model import UnlinkedChild
from app.domains.children.models import Child


async def mark_child_as_unlinked(
    db: AsyncSession,
    child_id: int,
    grace_period_days: int = 14,
) -> UnlinkedChild:

    now = datetime.now(timezone.utc)
    deletion_date = now + timedelta(days=grace_period_days)

    result = await db.execute(
        select(UnlinkedChild).where(UnlinkedChild.child_id == child_id)
    )
    existing = result.scalar_one_or_none()

    if existing:
        return existing

    unlinked = UnlinkedChild(
        child_id=child_id,
        unlinked_at=now,
        deletion_scheduled_at=deletion_date,
    )
    db.add(unlinked)
    await db.commit()
    await db.refresh(unlinked)
    return unlinked


async def remove_unlinked_status(
    db: AsyncSession,
    child_id: int,
) -> bool:

    result = await db.execute(
        select(UnlinkedChild).where(UnlinkedChild.child_id == child_id)
    )
    unlinked = result.scalar_one_or_none()

    if not unlinked:
        return False

    await db.delete(unlinked)
    await db.commit()
    return True


async def get_unlinked_children_ready_for_deletion(
    db: AsyncSession,
) -> List[UnlinkedChild]:

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(UnlinkedChild)
        .options(selectinload(UnlinkedChild.child))
        .where(UnlinkedChild.deletion_scheduled_at <= now)
    )
    return list(result.scalars().all())


async def get_all_unlinked_children(
    db: AsyncSession,
) -> List[UnlinkedChild]:

    result = await db.execute(
        select(UnlinkedChild)
        .options(selectinload(UnlinkedChild.child))
    )
    return list(result.scalars().all())


async def delete_unlinked_child(
    db: AsyncSession,
    child_id: int,
) -> bool:
    
    result = await db.execute(
        select(Child).where(Child.id == child_id)
    )
    child = result.scalar_one_or_none()

    if not child:
        return False

    await db.delete(child)
    await db.commit()
    return True