import pytest
from datetime import datetime, timedelta, timezone

from sqlalchemy import Integer, Column, DateTime
from sqlalchemy.orm import declarative_base
from freezegun import freeze_time

Base = declarative_base()


class TestUnlinkedChild(Base):
    __tablename__ = "unlinked_children_test"

    id = Column(Integer, primary_key=True)
    child_id = Column(Integer, nullable=False)
    unlinked_at = Column(DateTime(timezone=True), nullable=False)
    deletion_scheduled_at = Column(DateTime(timezone=True), nullable=False)

    @property
    def days_until_deletion(self) -> int:
        now = datetime.now(timezone.utc)
        remaining = self.deletion_scheduled_at - now
        return max(0, remaining.days)

    @property
    def is_ready_for_deletion(self) -> bool:
        return datetime.now(timezone.utc) >= self.deletion_scheduled_at


def _make_unlinked_child(
    *,
    child_id: int = 1,
    unlinked_at: datetime,
    deletion_scheduled_at: datetime,
) -> TestUnlinkedChild:
    return TestUnlinkedChild(
        child_id=child_id,
        unlinked_at=unlinked_at,
        deletion_scheduled_at=deletion_scheduled_at,
    )


# ---------- days_until_deletion ----------


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_days_until_deletion_future_date_positive_days():
    now = datetime.now(timezone.utc)
    deletion_date = now + timedelta(days=7, hours=1)

    uc = _make_unlinked_child(
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=deletion_date,
    )

    assert uc.days_until_deletion == 7


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_days_until_deletion_exact_now_returns_zero():
    now = datetime.now(timezone.utc)

    uc = _make_unlinked_child(
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now,
    )

    assert uc.days_until_deletion == 0


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_days_until_deletion_past_date_clamped_to_zero():
    now = datetime.now(timezone.utc)
    deletion_date = now - timedelta(days=3, hours=5)

    uc = _make_unlinked_child(
        unlinked_at=deletion_date - timedelta(days=1),
        deletion_scheduled_at=deletion_date,
    )

    assert uc.days_until_deletion == 0


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_days_until_deletion_future_less_than_one_day_results_zero_days():
    now = datetime.now(timezone.utc)
    deletion_date = now + timedelta(hours=23, minutes=59)

    uc = _make_unlinked_child(
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=deletion_date,
    )

    assert uc.days_until_deletion == 0


# ---------- is_ready_for_deletion ----------


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_is_ready_for_deletion_false_when_deletion_in_future():
    now = datetime.now(timezone.utc)
    deletion_date = now + timedelta(days=1)

    uc = _make_unlinked_child(
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=deletion_date,
    )

    assert uc.is_ready_for_deletion is False


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_is_ready_for_deletion_true_when_deletion_exact_now():
    now = datetime.now(timezone.utc)

    uc = _make_unlinked_child(
        unlinked_at=now - timedelta(days=1),
        deletion_scheduled_at=now,
    )

    assert uc.is_ready_for_deletion is True


@pytest.mark.solitary
@freeze_time("2025-01-10T12:00:00Z")
def test_is_ready_for_deletion_true_when_deletion_in_past():
    now = datetime.now(timezone.utc)
    deletion_date = now - timedelta(minutes=1)

    uc = _make_unlinked_child(
        unlinked_at=deletion_date - timedelta(days=1),
        deletion_scheduled_at=deletion_date,
    )

    assert uc.is_ready_for_deletion is True
