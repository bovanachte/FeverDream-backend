# tests/solitary_tests/test_fever_profile_scheduler.py

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from services import fever_profile_scheduler as module
from services.fever_profile_scheduler import (
    FeverProfileScheduler,
    get_scheduler,
    start_scheduler,
    stop_scheduler,
    switch_scheduler_mode,
    trigger_manual_analysis,
)


@pytest.mark.solitary
def test_start_daily_mode_schedules_jobs_and_starts():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="daily")

        s.start()

        assert scheduler_mock.add_job.call_count == 2
        scheduler_mock.start.assert_called_once()
        assert s._is_running is True
        logger_mock.info.assert_any_call(
            "Scheduling fever profile analysis: Daily at 23:59"
        )
        logger_mock.info.assert_any_call(
            "Fever profile scheduler started successfully"
        )


@pytest.mark.solitary
def test_start_weekly_mode_schedules_jobs_and_starts():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="weekly")

        s.start()

        assert scheduler_mock.add_job.call_count == 2
        scheduler_mock.start.assert_called_once()
        assert s._is_running is True
        logger_mock.info.assert_any_call(
            "Scheduling fever profile analysis: Weekly on Sunday at 23:59"
        )


@pytest.mark.solitary
def test_start_with_invalid_mode_raises_value_error():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock):
        s = FeverProfileScheduler(mode="invalid")

        with pytest.raises(ValueError):
            s.start()

        scheduler_mock.start.assert_not_called()


@pytest.mark.solitary
def test_start_when_already_running_logs_warning_and_does_not_restart():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="daily")
        s._is_running = True

        s.start()

        scheduler_mock.add_job.assert_not_called()
        scheduler_mock.start.assert_not_called()
        logger_mock.warning.assert_called_once_with("Scheduler is already running")

@pytest.mark.solitary
def test_stop_shuts_down_when_running():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger"):
        s = FeverProfileScheduler(mode="daily")
        s._is_running = True

        s.stop()

        scheduler_mock.shutdown.assert_called_once()
        assert s._is_running is False


@pytest.mark.solitary
def test_stop_logs_warning_when_not_running():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="daily")
        s._is_running = False

        s.stop()

        scheduler_mock.shutdown.assert_not_called()
        logger_mock.warning.assert_called_once_with("Scheduler is not running")

@pytest.mark.solitary
def test_switch_mode_invalid_raises_value_error():
    s = FeverProfileScheduler(mode="daily")

    with pytest.raises(ValueError):
        s.switch_mode("foo")


@pytest.mark.solitary
def test_switch_mode_changes_mode_and_logs_when_not_running():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="daily")
        s._is_running = False

        s.switch_mode("weekly")

        assert s.mode == "weekly"
        logger_mock.info.assert_any_call(
            "Switched fever profile scheduler to weekly mode"
        )
        scheduler_mock.start.assert_not_called()


@pytest.mark.solitary
def test_switch_mode_restarts_when_was_running():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="daily")
        s._is_running = True

        s.switch_mode("weekly")

        scheduler_mock.shutdown.assert_called_once()
        assert s.mode == "weekly"
        scheduler_mock.start.assert_called_once()
        logger_mock.info.assert_any_call(
            "Switched fever profile scheduler to weekly mode"
        )

@pytest.mark.solitary
def test_run_now_starts_if_not_running_and_adds_manual_job():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger") as logger_mock:
        s = FeverProfileScheduler(mode="daily")
        s._is_running = False

        s.run_now()

        scheduler_mock.start.assert_called_once()
        assert s._is_running is True
        assert scheduler_mock.add_job.call_count >= 2
        logger_mock.info.assert_any_call(
            "Triggering immediate fever profile analysis"
        )


@pytest.mark.solitary
def test_run_now_when_running_only_adds_manual_job():
    scheduler_mock = MagicMock()
    with patch.object(module, "AsyncIOScheduler", return_value=scheduler_mock), \
         patch.object(module, "logger"):
        s = FeverProfileScheduler(mode="daily")
        s._is_running = True

        s.run_now()

        scheduler_mock.start.assert_not_called()
        scheduler_mock.add_job.assert_called_once()

@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_all_active_children_happy_path():
    s = FeverProfileScheduler(mode="daily")

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx = AsyncMock()
    session_ctx.__aenter__.return_value = session_mock
    session_ctx.__aexit__.return_value = False
    async_session_factory = MagicMock(return_value=session_ctx)

    child1 = MagicMock(id=1, name="Alice")
    child2 = MagicMock(id=2, name="Bob")

    with patch.object(module, "get_engine", return_value=engine_mock) as get_engine_mock, \
         patch.object(module, "get_sessionmaker", return_value=async_session_factory) as get_sm_mock, \
         patch.object(FeverProfileScheduler, "_get_active_children", new=AsyncMock(return_value=[child1, child2])) as get_children_mock, \
         patch.object(module, "update_fever_profile_analysis", new=AsyncMock()) as update_mock, \
         patch.object(module, "logger") as logger_mock:
        profile1 = MagicMock(total_fever_episodes=3)
        profile2 = MagicMock(total_fever_episodes=1)
        update_mock.side_effect = [profile1, profile2]

        await s.analyze_all_active_children()

        get_engine_mock.assert_called_once()
        get_sm_mock.assert_called_once_with(engine_mock)
        async_session_factory.assert_called_once()
        get_children_mock.assert_awaited_once_with(session_mock)
        assert update_mock.await_count == 2
        engine_mock.dispose.assert_awaited_once()
        logger_mock.info.assert_any_call(
            "Fever profile analysis complete: 2 success, 0 errors"
        )

@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_all_active_children_handles_child_errors_and_continues():
    s = FeverProfileScheduler(mode="daily")

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx = AsyncMock()
    session_ctx.__aenter__.return_value = session_mock
    session_ctx.__aexit__.return_value = False
    async_session_factory = MagicMock(return_value=session_ctx)

    child1 = MagicMock(id=1, name="Alice")
    child2 = MagicMock(id=2, name="Bob")

    async def update_side_effect(db, child_id, analysis_period_days, min_fever_threshold):
        if child_id == 1:
            raise RuntimeError("Boom")
        return MagicMock(total_fever_episodes=2)

    with patch.object(module, "get_engine", return_value=engine_mock), \
         patch.object(module, "get_sessionmaker", return_value=async_session_factory), \
         patch.object(FeverProfileScheduler, "_get_active_children", new=AsyncMock(return_value=[child1, child2])), \
         patch.object(module, "update_fever_profile_analysis", new=AsyncMock(side_effect=update_side_effect)) as update_mock, \
         patch.object(module, "logger") as logger_mock:
        await s.analyze_all_active_children()

        assert update_mock.await_count == 2

        error_calls = [
            call for call in logger_mock.error.call_args_list
            if "Error analyzing child 1" in str(call.args[0])
        ]
        assert error_calls, "Expected at least one error log for child 1"

        logger_mock.info.assert_any_call(
            "Fever profile analysis complete: 1 success, 1 errors"
        )
        engine_mock.dispose.assert_awaited_once()



@pytest.mark.solitary
@pytest.mark.asyncio
async def test_analyze_all_active_children_handles_fatal_error():
    s = FeverProfileScheduler(mode="daily")

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx = AsyncMock()
    session_ctx.__aenter__.return_value = session_mock
    session_ctx.__aexit__.return_value = False
    async_session_factory = MagicMock(return_value=session_ctx)

    with patch.object(module, "get_engine", return_value=engine_mock), \
         patch.object(module, "get_sessionmaker", return_value=async_session_factory), \
         patch.object(FeverProfileScheduler, "_get_active_children", new=AsyncMock(side_effect=RuntimeError("Fatal"))), \
         patch.object(module, "logger") as logger_mock:
        await s.analyze_all_active_children()

        logger_mock.error.assert_any_call(
            "Fatal error in fever profile analysis: Fatal", exc_info=True
        )
        engine_mock.dispose.assert_awaited_once()

@pytest.mark.solitary
@pytest.mark.asyncio
async def test_refresh_all_last_week_fever_happy_path():
    s = FeverProfileScheduler(mode="daily")

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx = AsyncMock()
    session_ctx.__aenter__.return_value = session_mock
    session_ctx.__aexit__.return_value = False
    async_session_factory = MagicMock(return_value=session_ctx)

    child1 = MagicMock(id=1, name="Alice")
    child2 = MagicMock(id=2, name="Bob")

    with patch.object(module, "get_engine", return_value=engine_mock), \
         patch.object(module, "get_sessionmaker", return_value=async_session_factory), \
         patch.object(FeverProfileScheduler, "_get_active_children", new=AsyncMock(return_value=[child1, child2])), \
         patch.object(module, "refresh_last_week_fever", new=AsyncMock()) as refresh_mock, \
         patch.object(module, "logger") as logger_mock:
        await s.refresh_all_last_week_fever()

        assert refresh_mock.await_count == 2
        refresh_mock.assert_any_await(session_mock, 1)
        refresh_mock.assert_any_await(session_mock, 2)
        engine_mock.dispose.assert_awaited_once()
        logger_mock.info.assert_any_call(
            "Refreshing last-week fever for 2 children"
        )


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_refresh_all_last_week_fever_handles_child_errors_and_continues():
    s = FeverProfileScheduler(mode="daily")

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx = AsyncMock()
    session_ctx.__aenter__.return_value = session_mock
    session_ctx.__aexit__.return_value = False
    async_session_factory = MagicMock(return_value=session_ctx)

    child1 = MagicMock(id=1, name="Alice")
    child2 = MagicMock(id=2, name="Bob")

    async def refresh_side_effect(db, child_id):
        if child_id == 1:
            raise RuntimeError("Boom")
        return None

    with patch.object(module, "get_engine", return_value=engine_mock), \
         patch.object(module, "get_sessionmaker", return_value=async_session_factory), \
         patch.object(FeverProfileScheduler, "_get_active_children", new=AsyncMock(return_value=[child1, child2])), \
         patch.object(module, "refresh_last_week_fever", new=AsyncMock(side_effect=refresh_side_effect)) as refresh_mock, \
         patch.object(module, "logger") as logger_mock:
        await s.refresh_all_last_week_fever()

        assert refresh_mock.await_count == 2
        logger_mock.error.assert_any_call(
            "Error refreshing last-week fever for child 1: Boom", exc_info=True
        )
        engine_mock.dispose.assert_awaited_once()


@pytest.mark.solitary
@pytest.mark.asyncio
async def test_refresh_all_last_week_fever_handles_fatal_error():
    s = FeverProfileScheduler(mode="daily")

    engine_mock = AsyncMock()
    session_mock = AsyncMock()
    session_ctx = AsyncMock()
    session_ctx.__aenter__.return_value = session_mock
    session_ctx.__aexit__.return_value = False
    async_session_factory = MagicMock(return_value=session_ctx)

    with patch.object(module, "get_engine", return_value=engine_mock), \
         patch.object(module, "get_sessionmaker", return_value=async_session_factory), \
         patch.object(FeverProfileScheduler, "_get_active_children", new=AsyncMock(side_effect=RuntimeError("Fatal"))), \
         patch.object(module, "logger") as logger_mock:
        await s.refresh_all_last_week_fever()

        logger_mock.error.assert_any_call(
            "Fatal error in last-week fever refresh: Fatal", exc_info=True
        )
        engine_mock.dispose.assert_awaited_once()

@pytest.mark.solitary
def test_get_scheduler_returns_singleton():
    module._scheduler = None

    s1 = get_scheduler()
    s2 = get_scheduler()

    assert s1 is s2


@pytest.mark.solitary
def test_start_scheduler_sets_mode_and_starts():
    with patch.object(module, "get_scheduler") as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        start_scheduler(mode="weekly")

        assert instance.mode == "weekly"
        instance.start.assert_called_once()


@pytest.mark.solitary
def test_stop_scheduler_uses_singleton():
    with patch.object(module, "get_scheduler") as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        stop_scheduler()

        instance.stop.assert_called_once()


@pytest.mark.solitary
def test_switch_scheduler_mode_uses_singleton():
    with patch.object(module, "get_scheduler") as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        switch_scheduler_mode("weekly")

        instance.switch_mode.assert_called_once_with("weekly")


@pytest.mark.solitary
def test_trigger_manual_analysis_uses_singleton():
    with patch.object(module, "get_scheduler") as get_sched_mock:
        instance = MagicMock()
        get_sched_mock.return_value = instance

        trigger_manual_analysis()

        instance.run_now.assert_called_once()
