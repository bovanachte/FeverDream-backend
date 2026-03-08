# app/services/fever_profile_scheduler.py
import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_engine, get_sessionmaker
from app.domains.children.models import Child
from app.domains.fever_profile.crud import update_fever_profile_analysis
from app.domains.temperature.models import TemperatureReading

logger = logging.getLogger(__name__)


class FeverProfileScheduler:
    """
    Supports 2 modes:
    - Daily: Runs every day at 23:59
    - Weekly: Runs every Sunday at 23:59
    """
    def __init__(self, mode: str = "weekly"):
        # mode: "daily" or "weekly" (default: weekly)
        self.scheduler = AsyncIOScheduler()
        self.mode = mode
        self._is_running = False

    async def analyze_all_active_children(self):

        logger.info(f"Starting automated fever profile analysis ({self.mode} mode)")

        engine = get_engine()
        async_session = get_sessionmaker(engine)

        async with async_session() as db:
            try:
                # Get all children with recent temperature data
                children_with_data = await self._get_active_children(db)

                logger.info(f"Found {len(children_with_data)} children with recent data")

                success_count = 0
                error_count = 0

                for child in children_with_data:
                    try:
                        # Update fever profile
                        profile = await update_fever_profile_analysis(
                            db,
                            child_id=child.id,
                            analysis_period_days=30,
                            min_fever_threshold=38.0,
                        )

                        logger.info(
                            f"Updated fever profile for child {child.id} "
                            f"({child.name}): {profile.total_fever_episodes} episodes found"
                        )
                        success_count += 1

                    except Exception as e:
                        logger.error(
                            f"Error analyzing child {child.id} ({child.name}): {e}",
                            exc_info=True
                        )
                        error_count += 1

                logger.info(
                    f"Fever profile analysis complete: "
                    f"{success_count} success, {error_count} errors"
                )

            except Exception as e:
                logger.error(f"Fatal error in fever profile analysis: {e}", exc_info=True)
            finally:
                await engine.dispose()

    async def _get_active_children(self, db: AsyncSession) -> list[Child]:
        from datetime import timedelta

        cutoff_date = datetime.now(timezone.utc) - timedelta(days=7)

        # Get unique child IDs with recent temperature data
        result = await db.execute(
            select(TemperatureReading.child_id)
            .where(TemperatureReading.recorded_at >= cutoff_date)
            .distinct()
        )
        active_child_ids = [row[0] for row in result.fetchall()]

        if not active_child_ids:
            return []

        # Get child objects
        result = await db.execute(
            select(Child).where(Child.id.in_(active_child_ids))
        )
        return list(result.scalars().all())

    def start(self):
        if self._is_running:
            logger.warning("Scheduler is already running")
            return

        if self.mode == "daily":
            trigger = CronTrigger(hour=23, minute=59)
            logger.info("Scheduling fever profile analysis: Daily at 23:59")
        elif self.mode == "weekly":
            trigger = CronTrigger(day_of_week=6, hour=23, minute=59)
            logger.info("Scheduling fever profile analysis: Weekly on Sunday at 23:59")
        else:
            raise ValueError(f"Invalid mode: {self.mode}. Must be 'daily' or 'weekly'")

        self.scheduler.add_job(
            self.analyze_all_active_children,
            trigger=trigger,
            id="fever_profile_analysis",
            name="Automated Fever Profile Analysis",
            replace_existing=True,
        )

        self.scheduler.start()
        self._is_running = True
        logger.info("Fever profile scheduler started successfully")

    def stop(self):
        if not self._is_running:
            logger.warning("Scheduler is not running")
            return

        self.scheduler.shutdown()
        self._is_running = False
        logger.info("Fever profile scheduler stopped")

    def switch_mode(self, new_mode: str):
        if new_mode not in ["daily", "weekly"]:
            raise ValueError(f"Invalid mode: {new_mode}. Must be 'daily' or 'weekly'")

        was_running = self._is_running

        if was_running:
            self.stop()

        self.mode = new_mode
        logger.info(f"Switched fever profile scheduler to {new_mode} mode")

        if was_running:
            self.start()

    def run_now(self):
        if not self._is_running:
            logger.warning("Scheduler not running, starting it first")
            self.start()

        logger.info("Triggering immediate fever profile analysis")
        self.scheduler.add_job(
            self.analyze_all_active_children,
            id="fever_profile_analysis_manual",
            name="Manual Fever Profile Analysis",
            replace_existing=True,
        )


# Global scheduler instance
_scheduler: Optional[FeverProfileScheduler] = None


def get_scheduler() -> FeverProfileScheduler:
    global _scheduler
    if _scheduler is None:
        # Default to weekly mode
        _scheduler = FeverProfileScheduler(mode="weekly")
    return _scheduler


def start_scheduler(mode: str = "weekly"):
    scheduler = get_scheduler()
    scheduler.mode = mode
    scheduler.start()


def stop_scheduler():
    scheduler = get_scheduler()
    scheduler.stop()


def switch_scheduler_mode(new_mode: str):
    scheduler = get_scheduler()
    scheduler.switch_mode(new_mode)


def trigger_manual_analysis():
    scheduler = get_scheduler()
    scheduler.run_now()