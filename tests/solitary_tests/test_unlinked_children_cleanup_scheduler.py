import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from domains.unlinked_children import scheduler as scheduler_module
from domains.unlinked_children.scheduler import (
    UnlinkedChildrenCleanupScheduler,
    get_cleanup_scheduler,
    start_cleanup_scheduler,
    stop_cleanup_scheduler,
    trigger_manual_cleanup,
)


@pytest.mark.solitary
def test_start_starts_scheduler_and_schedules_job():
    scheduler_mock = MagicMock()
    with patch.object(
        scheduler_module, "AsyncIOScheduler", return_value=scheduler_mock
    ), patch.object(scheduler_module, "logger") as logger_mock:
        s = UnlinkedChildrenCleanupScheduler()

        s.start()

        scheduler_mock.add_job.assert_called_once()
        scheduler_mock.start.assert_called_once()
        assert s._is_running is True
        logger_mock.info.assert_any_call(
            "Scheduling unlinked children cleanup: Daily at 23:59"
        )
        logger_mock.info.assert_any_call(
            "Unlinked children cleanup scheduler started successfully"
        )


@pytest.mark.solitary
def test_start_when_already_running_logs_warning_and_does_not_start_again():
    scheduler_mock = MagicMock()
    with patch.object(
        scheduler_module, "AsyncIOScheduler", return_value=scheduler_mock
    ), patch.object(scheduler_module, "logger") as logger_mock:
        s = UnlinkedChildrenCleanupScheduler()
        s._is_running = True

        s.start()

        scheduler_mock.add_job.assert_not_called()
        scheduler_mock.start.assert_not_called()
        logger_mock.warning.assert_called_once_with(
            "Unlinked children cleanup scheduler is already running"
        )


@pytest.mark.solitary
def test_stop_shuts_down_when_running():
    scheduler_mock = MagicMock()
    with patch.object(
        scheduler_module, "AsyncIOScheduler", return_value=scheduler_mock
    ), patch.object(scheduler_module, "logger"):
        s = UnlinkedChildrenCleanupScheduler()
        s._is_running = True

        s.stop()

        scheduler_mock.shutdown.assert_called_once()
        assert s._is_running is False


@pytest.mark.solitary
def test_stop_logs_warning_when_not_running():
    scheduler_mock = MagicMock()
    with patch.object(
        scheduler_module, "AsyncIOScheduler", return_value=scheduler_mock
    ), patch.object(scheduler_module, "logger") as logger_mock:
        s = UnlinkedChildrenCleanupScheduler()
        s._is_running = False

        s.stop()

        scheduler_mock.shutdown.assert_not_called()
        logger_mock.warning.assert_called_once_with(
            "Unlinked children cleanup scheduler is not running"
        )

@pytest.mark.solitary
def test_run_now_starts_scheduler_if_not_running_and_adds_manual_job():
    scheduler_mock = MagicMock()
    with patch.object(
        scheduler_module, "AsyncIOScheduler", return_value=scheduler_mock
    ), patch.object(scheduler_module, "logger") as logger_mock:
        s = UnlinkedChildrenCleanupScheduler()
        s._is_running = False

        s.run_now()

        scheduler_mock.start.assert_called_once()
        assert s._is_running is True
        assert scheduler_mock.add_job.call_count >= 2
        logger_mock.info.assert_any_call(
            "Triggering immediate unlinked children cleanup"
        )


@pytest.mark.solitary
def test_run_now_when_running_only_adds_manual_job():
    scheduler_mock = MagicMock()
    with patch.object(
        scheduler_module, "AsyncIOScheduler", return_value=scheduler_mock
    ), patch.object(scheduler_module, "logger"):
        s = UnlinkedChildrenCleanupScheduler()
        s._is_running = True

        s.run_now()

        scheduler_mock.start.assert_not_called()
        scheduler_mock.add_job.assert_called_once()

@pytest.mark.solitary
@pytest.mark.asyncio
async def test_cleanup_unlinked_children_happy_path_logs_and_deletes():
    s = UnlinkedChildrenCleanupScheduler()

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx_manager = AsyncMock()
    session_ctx_manager.__aenter__.return_value = session_mock
    session_ctx_manager.__aexit__.return_value = False

    async_session_factory = MagicMock(return_value=session_ctx_manager)

    with patch.object(
        scheduler_module, "get_engine", return_value=engine_mock
    ) as get_engine_mock, patch.object(
        scheduler_module,
        "get_sessionmaker",
        return_value=async_session_factory,
    ) as get_sessionmaker_mock, patch.object(
        scheduler_module,
        "check_and_restore_unlinked_children",
        new=AsyncMock(return_value=[1, 2]),
    ) as restore_mock, patch.object(
        scheduler_module,
        "get_unlinked_children_ready_for_deletion",
        new=AsyncMock(),
    ) as ready_mock, patch.object(
        scheduler_module,
        "delete_unlinked_child",
        new=AsyncMock(return_value=True),
    ) as delete_mock, patch.object(
        scheduler_module, "logger"
    ) as logger_mock:
        unlinked = [MagicMock(child_id=10, unlinked_at="2025-01-01")]
        ready_mock.return_value = unlinked

        await s.cleanup_unlinked_children()

        get_engine_mock.assert_called_once()
        get_sessionmaker_mock.assert_called_once_with(engine_mock)
        async_session_factory.assert_called_once()
        restore_mock.assert_awaited_once_with(session_mock)
        ready_mock.assert_awaited_once_with(session_mock)
        delete_mock.assert_awaited_once_with(session_mock, 10)
        engine_mock.dispose.assert_awaited_once()
        logger_mock.info.assert_any_call(
            "Unlinked children cleanup complete: 1 deleted, 2 restored"
        )


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_cleanup_unlinked_children_handles_delete_exceptions_and_continues():
    s = UnlinkedChildrenCleanupScheduler()

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx_manager = AsyncMock()
    session_ctx_manager.__aenter__.return_value = session_mock
    session_ctx_manager.__aexit__.return_value = False

    async_session_factory = MagicMock(return_value=session_ctx_manager)

    erroring_unlinked = MagicMock(child_id=10, unlinked_at="2025-01-01")
    ok_unlinked = MagicMock(child_id=11, unlinked_at="2025-01-02")

    async def delete_side_effect(db, child_id):
        if child_id == 10:
            raise RuntimeError("Boom")
        return True

    with patch.object(
        scheduler_module, "get_engine", return_value=engine_mock
    ), patch.object(
        scheduler_module,
        "get_sessionmaker",
        return_value=async_session_factory,
    ), patch.object(
        scheduler_module,
        "check_and_restore_unlinked_children",
        new=AsyncMock(return_value=[]),
    ), patch.object(
        scheduler_module,
        "get_unlinked_children_ready_for_deletion",
        new=AsyncMock(return_value=[erroring_unlinked, ok_unlinked]),
    ), patch.object(
        scheduler_module,
        "delete_unlinked_child",
        new=AsyncMock(side_effect=delete_side_effect),
    ) as delete_mock, patch.object(
        scheduler_module, "logger"
    ) as logger_mock:
        await s.cleanup_unlinked_children()

        async_session_factory.assert_called_once()
        assert delete_mock.await_count == 2
        logger_mock.error.assert_any_call(
            "Error deleting unlinked child 10: Boom", exc_info=True
        )
        logger_mock.info.assert_any_call(
            "Unlinked children cleanup complete: 1 deleted, 0 restored"
        )
        engine_mock.dispose.assert_awaited_once()


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_cleanup_unlinked_children_handles_fatal_exception():
    s = UnlinkedChildrenCleanupScheduler()

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx_manager = AsyncMock()
    session_ctx_manager.__aenter__.return_value = session_mock
    session_ctx_manager.__aexit__.return_value = False

    async_session_factory = MagicMock(return_value=session_ctx_manager)

    with patch.object(
        scheduler_module, "get_engine", return_value=engine_mock
    ), patch.object(
        scheduler_module,
        "get_sessionmaker",
        return_value=async_session_factory,
    ), patch.object(
        scheduler_module,
        "check_and_restore_unlinked_children",
        new=AsyncMock(side_effect=RuntimeError("Fatal")),
    ) as restore_mock, patch.object(
        scheduler_module, "logger"
    ) as logger_mock:
        await s.cleanup_unlinked_children()

        async_session_factory.assert_called_once()
        restore_mock.assert_awaited_once_with(session_mock)
        logger_mock.error.assert_any_call(
            "Fatal error in unlinked children cleanup: Fatal", exc_info=True
        )
        engine_mock.dispose.assert_awaited_once()


@pytest.mark.solitary
def test_get_cleanup_scheduler_returns_singleton():
    scheduler_module._cleanup_scheduler = None

    s1 = get_cleanup_scheduler()
    s2 = get_cleanup_scheduler()

    assert s1 is s2


@pytest.mark.solitary
def test_start_cleanup_scheduler_uses_singleton():
    with patch.object(
        scheduler_module, "get_cleanup_scheduler"
    ) as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        start_cleanup_scheduler()

        instance.start.assert_called_once()


@pytest.mark.solitary
def test_stop_cleanup_scheduler_uses_singleton():
    with patch.object(
        scheduler_module, "get_cleanup_scheduler"
    ) as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        stop_cleanup_scheduler()

        instance.stop.assert_called_once()


@pytest.mark.solitary
def test_trigger_manual_cleanup_uses_singleton():
    with patch.object(
        scheduler_module, "get_cleanup_scheduler"
    ) as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        trigger_manual_cleanup()

        instance.run_now.assert_called_once()
