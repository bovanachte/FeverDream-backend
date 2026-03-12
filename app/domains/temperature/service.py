# app/domains/temperature/deletion_service.py

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.temperature.models import TemperatureReading
from app.domains.children.models import Child
from app.domains.parents.models import ParentProfile
from app.domains.parents.fcm_service import send_fcm_multicast
from dataclasses import dataclass


def classify_range(value: float) -> str:
    if value < 36.0:
        return "hypothermia"
    if 36.0 <= value < 36.5:
        return "low"
    if 36.5 <= value < 38.0:
        return "normal"
    if 38.0 <= value < 39.0:
        return "fever"
    return "high fever"  # >= 39.0


def _rate_c_per_hour(
    v1: float,
    t1: datetime,
    v2: float,
    t2: datetime,
) -> Optional[float]:
    dt_hours = (t2 - t1).total_seconds() / 3600.0
    if dt_hours <= 0:
        return None
    return (v2 - v1) / dt_hours


@dataclass
class ReadingLike:
    value: float
    recorded_at: datetime


def classify_trend(readings) -> Optional[str]:
    if len(readings) < 3:
        return None

    first = readings[0]
    last = readings[-1]
    prev = readings[-2]

    global_rate = _rate_c_per_hour(
        first.value, first.recorded_at, last.value, last.recorded_at
    )
    last_rate = _rate_c_per_hour(
        prev.value, prev.recorded_at, last.value, last.recorded_at
    )

    if global_rate is None or last_rate is None:
        return None

    if last_rate >= 2.0:
        return "rapidly rising"
    if last_rate <= -2.0:
        return "rapidly dropping"

    if global_rate >= 1.0:
        return "rapidly rising"
    if 0.3 <= global_rate < 1.0:
        return "rising slowly"
    if -0.3 < global_rate < 0.3:
        return "stable"
    if global_rate <= -1.0:
        return "rapidly dropping"
    if -1.0 < global_rate <= -0.3:
        return "dropping slowly"

    return "stable"


async def process_new_reading(
    db: AsyncSession,
    *,
    child_id: int,
    sensor_id: Optional[int],
    value: float,
    window_minutes: int = 60,
) -> tuple[
    bool,
    Literal["hypothermia", "fever", "high fever"] | str,
    Literal["rapidly rising", "rapidly dropping"] | str | None,
]:
    # Use timezone-aware UTC
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=window_minutes)

    result = await db.execute(
        select(TemperatureReading)
        .where(
            TemperatureReading.child_id == child_id,
            TemperatureReading.recorded_at >= window_start,
        )
        .order_by(TemperatureReading.recorded_at)
    )
    previous_rows = list(result.scalars())

    previous = [
        ReadingLike(value=row.value, recorded_at=row.recorded_at)
        for row in previous_rows
    ]

    temp_list = previous + [
        ReadingLike(
            value=value,
            recorded_at=now,
        )
    ]

    trend_status = classify_trend(temp_list)
    range_status = classify_range(value)

    should_alert = (
            range_status in {"hypothermia", "high fever"}
            or trend_status in {"rapidly rising", "rapidly dropping"}
    )

    return should_alert, range_status, trend_status


async def trigger_fever_alert(
    db: AsyncSession,
    *,
    child_id: int,
    range_status: str,
    trend_status: Optional[str],
) -> None:
    """
    Send an FCM push notification to all parents linked to the given child.

    Looks up every parent associated with child_id, collects their FCM tokens
    (skipping parents without a token or with push_notifications disabled),
    and dispatches a multicast notification via Firebase Cloud Messaging.

    Called automatically from the temperature router when process_new_reading()
    determines that the reading warrants an alert (fever, hypothermia, or rapid
    temperature change).
    """
    result = await db.execute(
        select(Child)
        .options(
            selectinload(Child.parents).selectinload(ParentProfile.settings)
        )
        .where(Child.id == child_id)
    )
    child = result.scalar_one_or_none()
    if not child:
        return

    tokens = [
        parent.fcm_token
        for parent in child.parents
        if parent.fcm_token
        and (parent.settings is None or parent.settings.push_notifications)
    ]

    if not tokens:
        return

    trend_part = f" and {trend_status}" if trend_status else ""
    await send_fcm_multicast(
        tokens=tokens,
        title=f"⚠️ {child.name} — {range_status.title()}",
        body=f"Temperature is {range_status}{trend_part}",
        data={
            "child_id": str(child_id),
            "child_name": child.name,
            "range_status": range_status,
            "trend_status": trend_status or "",
        },
    )
