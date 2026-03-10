# app/domains/last_week_fever/crud.py
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.last_week_fever.models import LastWeekFever
from app.domains.last_week_fever.service import build_last_week_data


async def get_last_week_fever(db: AsyncSession, child_id: int) -> Optional[LastWeekFever]:
    result = await db.execute(
        select(LastWeekFever).where(LastWeekFever.child_id == child_id)
    )
    return result.scalar_one_or_none()


async def refresh_last_week_fever(db: AsyncSession, child_id: int) -> LastWeekFever:
    data = await build_last_week_data(db, child_id)
    now_iso = datetime.now(timezone.utc).isoformat()

    record = await get_last_week_fever(db, child_id)
    if record:
        for field, value in data.items():
            setattr(record, field, value)
        record.last_updated = now_iso
    else:
        record = LastWeekFever(child_id=child_id, last_updated=now_iso, **data)
        db.add(record)

    await db.commit()
    await db.refresh(record)
    return record