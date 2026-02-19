# app/domains/events/router.py
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from .schemas import EventCreate, EventResponse, EventUpdate
from .crud import (
    create_event,
    get_event,
    get_events_for_child,
    update_event,
    delete_event,
)

router = APIRouter(prefix="/events", tags=["events"])


@router.post("/", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
async def create_event_endpoint(
    event_in: EventCreate,
    db: AsyncSession = Depends(get_db),
):
    event = await create_event(db, event_in)
    return event


@router.get("/{event_id}", response_model=EventResponse)
async def get_event_endpoint(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    event = await get_event(db, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


@router.get("/child/{child_id}", response_model=List[EventResponse])
async def list_events_for_child_endpoint(
    child_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    events = await get_events_for_child(db, child_id, limit=limit)
    return events


@router.patch("/{event_id}", response_model=EventResponse)
async def update_event_endpoint(
    event_id: int,
    event_in: EventUpdate,
    db: AsyncSession = Depends(get_db),
):
    event = await update_event(db, event_id, event_in)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return event


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event_endpoint(
    event_id: int,
    db: AsyncSession = Depends(get_db),
):
    ok = await delete_event(db, event_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Event not found")
    return
