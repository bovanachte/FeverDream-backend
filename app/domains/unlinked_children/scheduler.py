import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_engine, get_sessionmaker
from app.domains.unlinked_children.crud import (
    get_unlinked_children_ready_for_deletion,
    delete_unlinked_child,
)
from app.domains.parents.deletion_service import check_and_restore_unlinked_children

logger = logging.getLogger(__name__)


class UnlinkedChildrenCleanupScheduler:
    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self._is_running = False

    async def cleanup_unlinked_children(self):
        logger.info("Starting unlinked children cleanup task")

        engine = get_engine()
        async_session = get_sessionmaker(engine)

        async with async_session() as db:
            try:
                restored_ids = await check_and_restore_unlinked_children(db)
                if restored_ids:
                    logger.info(
                        f"Restored {len(restored_ids)} children that are no longer unlinked: {restored_ids}"
                    )

                unlinked_ready = await get_unlinked_children_ready_for_deletion(db)

                logger.info(
                    f"Found {len(unlinked_ready)} unlinked children ready for deletion"
                )

                deleted_count = 0
                for unlinked in unlinked_ready:
                    try:
                        success = await delete_unlinked_child(db, unlinked.child_id)
                        if success:
                            logger.info(
                                f"Deleted unlinked child {unlinked.child_id} "
                                f"(unlinked since {unlinked.unlinked_at})"
                            )
                            deleted_count += 1
                    except Exception as e:
                        logger.error(
                            f"Error deleting unlinked child {unlinked.child_id}: {e}",
                            exc_info=True,
                        )

                logger.info(
                    f"Unlinked children cleanup complete: {deleted_count} deleted, {len(restored_ids)} restored"
                )

            except Exception as e:
                logger.error(f"Fatal error in unlinked children cleanup: {e}", exc_info=True)
            finally:
                await engine.dispose()

    def start(self):
        if self._is_running:
            logger.warning("Unlinked children cleanup scheduler is already running")
            return

        trigger = CronTrigger(hour=23, minute=59)
        logger.info("Scheduling unlinked children cleanup: Daily at 23:59")

        self.scheduler.add_job(
            self.cleanup_unlinked_children,
            trigger=trigger,
            id="unlinked_children_cleanup",
            name="Unlinked Children Cleanup",
            replace_existing=True,
        )

        self.scheduler.start()
        self._is_running = True
        logger.info("Unlinked children cleanup scheduler started successfully")

    def stop(self):
        if not self._is_running:
            logger.warning("Unlinked children cleanup scheduler is not running")
            return

        self.scheduler.shutdown()
        self._is_running = False
        logger.info("Unlinked children cleanup scheduler stopped")

    def run_now(self):
        if not self._is_running:
            logger.warning("Scheduler not running, starting it first")
            self.start()

        logger.info("Triggering immediate unlinked children cleanup")
        self.scheduler.add_job(
            self.cleanup_unlinked_children,
            id="unlinked_children_cleanup_manual",
            name="Manual Unlinked Children Cleanup",
            replace_existing=True,
        )


_cleanup_scheduler = None


def get_cleanup_scheduler() -> UnlinkedChildrenCleanupScheduler:
    global _cleanup_scheduler
    if _cleanup_scheduler is None:
        _cleanup_scheduler = UnlinkedChildrenCleanupScheduler()
    return _cleanup_scheduler


def start_cleanup_scheduler():
    scheduler = get_cleanup_scheduler()
    scheduler.start()


def stop_cleanup_scheduler():
    scheduler = get_cleanup_scheduler()
    scheduler.stop()


def trigger_manual_cleanup():
    scheduler = get_cleanup_scheduler()
    scheduler.run_now()