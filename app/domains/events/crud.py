# app/domains/events/crud.py
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from .models import Event
from .schemas import EventCreate, EventUpdate


async def create_event(db: AsyncSession, event_in: EventCreate) -> Event:
    db_event = Event(**event_in.dict())
    db.add(db_event)
    await db.commit()
    await db.refresh(db_event)
    return db_event


async def get_event(db: AsyncSession, event_id: int) -> Optional[Event]:
    res = await db.execute(select(Event).where(Event.id == event_id))
    return res.scalar_one_or_none()


async def get_events_for_child(
    db: AsyncSession,
    child_id: int,
    limit: int = 100,
) -> List[Event]:
    res = await db.execute(
        select(Event)
        .where(Event.child_id == child_id)
        .order_by(desc(Event.occurred_at))
        .limit(limit)
    )
    return list(res.scalars().all())


async def update_event(
    db: AsyncSession,
    event_id: int,
    event_in: EventUpdate,
) -> Optional[Event]:
    event = await get_event(db, event_id)
    if not event:
        return None
    for field, value in event_in.dict(exclude_unset=True).items():
        setattr(event, field, value)
    await db.commit()
    await db.refresh(event)
    return event


async def delete_event(db: AsyncSession, event_id: int) -> bool:
    event = await get_event(db, event_id)
    if not event:
        return False
    await db.delete(event)
    await db.commit()
    return True
