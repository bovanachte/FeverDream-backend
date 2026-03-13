import pytest
from unittest.mock import AsyncMock, Mock, patch

from services.fever_profile_scheduler import (
    FeverProfileScheduler,
    get_scheduler,
    start_scheduler,
    stop_scheduler,
    switch_scheduler_mode,
    trigger_manual_analysis,
)


# ---------- Helpers ----------

class DummyLogger:
    def __init__(self):
        self.messages: list[tuple[str, str]] = []

    def info(self, msg, *args, **kwargs):
        self.messages.append(("info", msg % args if args else msg))

    def warning(self, msg, *args, **kwargs):
        self.messages.append(("warning", msg % args if args else msg))

    def error(self, msg, *args, **kwargs):
        self.messages.append(("error", msg % args if args else msg))


class DummyEngine:
    def __init__(self):
        self.disposed = False

    async def dispose(self):
        self.disposed = True


class DummySessionCtx:
    """
    Async contextmanager dat in plaats van een echte AsyncSession
    gewoon een fake db-object teruggeeft.
    """
    def __init__(self, db):
        self.db = db

    async def __aenter__(self):
        return self.db

    async def __aexit__(self, exc_type, exc, tb):
        return False


# ---------- analyze_all_active_children ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_all_active_children_no_children(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    async def fake_get_active_children(db):
        return []

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.analyze_all_active_children()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_all_active_children_multiple_success(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    class ChildObj:
        def __init__(self, id_, name):
            self.id = id_
            self.name = name

    children = [ChildObj(1, "Alice"), ChildObj(2, "Bob")]

    async def fake_get_active_children(db):
        return children

    async def fake_update(db, child_id, analysis_period_days, min_fever_threshold):
        return Mock(total_fever_episodes=3)

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.update_fever_profile_analysis",
        fake_update,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.analyze_all_active_children()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_all_active_children_partial_failure(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    class ChildObj:
        def __init__(self, id_, name):
            self.id = id_
            self.name = name

    children = [ChildObj(1, "Alice"), ChildObj(2, "Bob")]

    async def fake_get_active_children(db):
        return children

    async def fake_update(db, child_id, analysis_period_days, min_fever_threshold):
        if child_id == 2:
            raise Exception("boom")
        return Mock(total_fever_episodes=1)

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.update_fever_profile_analysis",
        fake_update,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    # Eén child gooit een exception, maar de hele run mag niet crashen
    await scheduler.analyze_all_active_children()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_analyze_all_active_children_fatal_error_before_loop(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    async def fake_get_active_children(db):
        raise RuntimeError("db down")

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.analyze_all_active_children()


# ---------- refresh_all_last_week_fever ----------

@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_all_last_week_fever_no_children(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    async def fake_get_active_children(db):
        return []

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.refresh_all_last_week_fever()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_all_last_week_fever_success(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    class ChildObj:
        def __init__(self, id_, name):
            self.id = id_
            self.name = name

    children = [ChildObj(1, "Alice"), ChildObj(2, "Bob")]

    async def fake_get_active_children(db):
        return children

    async def fake_refresh(db, child_id: int):
        # lege fake implementatie, we asserten enkel dat de run niet crasht
        return None

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.refresh_last_week_fever",
        fake_refresh,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.refresh_all_last_week_fever()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_all_last_week_fever_partial_failure(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    class ChildObj:
        def __init__(self, id_, name):
            self.id = id_
            self.name = name

    children = [ChildObj(1, "Alice"), ChildObj(2, "Bob")]

    async def fake_get_active_children(db):
        return children

    async def fake_refresh(db, child_id):
        if child_id == 2:
            raise Exception("boom")

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr(
        "services.fever_profile_scheduler.refresh_last_week_fever",
        fake_refresh,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.refresh_all_last_week_fever()


@pytest.mark.sociable
@pytest.mark.anyio
async def test_refresh_all_last_week_fever_fatal_error_before_loop(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")

    async def fake_get_active_children(db):
        raise RuntimeError("db down")

    def fake_get_engine():
        return DummyEngine()

    def fake_get_sessionmaker(_engine):
        return lambda: DummySessionCtx(Mock())

    monkeypatch.setattr(
        FeverProfileScheduler,
        "_get_active_children",
        fake_get_active_children,
    )
    monkeypatch.setattr("services.fever_profile_scheduler.get_engine", fake_get_engine)
    monkeypatch.setattr(
        "services.fever_profile_scheduler.get_sessionmaker",
        fake_get_sessionmaker,
    )

    await scheduler.refresh_all_last_week_fever()


# ---------- start / stop / switch_mode / run_now ----------

@pytest.mark.sociable
def test_start_daily_mode(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    mock_add_job = Mock()
    mock_start = Mock()
    scheduler.scheduler.add_job = mock_add_job
    scheduler.scheduler.start = mock_start

    scheduler.start()

    assert scheduler._is_running is True
    mock_start.assert_called_once()
    assert mock_add_job.call_count == 2


@pytest.mark.sociable
def test_start_weekly_mode(monkeypatch):
    scheduler = FeverProfileScheduler(mode="weekly")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    mock_add_job = Mock()
    mock_start = Mock()
    scheduler.scheduler.add_job = mock_add_job
    scheduler.scheduler.start = mock_start

    scheduler.start()

    assert scheduler._is_running is True


@pytest.mark.sociable
def test_start_already_running(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    scheduler._is_running = True
    scheduler.scheduler.add_job = Mock()
    scheduler.scheduler.start = Mock()

    scheduler.start()

    scheduler.scheduler.add_job.assert_not_called()
    scheduler.scheduler.start.assert_not_called()


@pytest.mark.sociable
def test_start_invalid_mode():
    scheduler = FeverProfileScheduler(mode="invalid")
    with pytest.raises(ValueError):
        scheduler.start()


@pytest.mark.sociable
def test_stop_happy(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    scheduler._is_running = True
    mock_shutdown = Mock()
    scheduler.scheduler.shutdown = mock_shutdown

    scheduler.stop()

    mock_shutdown.assert_called_once()
    assert scheduler._is_running is False


@pytest.mark.sociable
def test_stop_not_running(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    scheduler._is_running = False
    scheduler.scheduler.shutdown = Mock()

    scheduler.stop()

    scheduler.scheduler.shutdown.assert_not_called()


@pytest.mark.sociable
def test_switch_mode_running(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    scheduler._is_running = True
    scheduler.scheduler.shutdown = Mock()
    scheduler.scheduler.start = Mock()
    scheduler.scheduler.add_job = Mock()

    scheduler.switch_mode("weekly")

    assert scheduler.mode == "weekly"
    scheduler.scheduler.shutdown.assert_called_once()
    scheduler.scheduler.start.assert_called_once()


@pytest.mark.sociable
def test_switch_mode_invalid():
    scheduler = FeverProfileScheduler(mode="daily")
    with pytest.raises(ValueError):
        scheduler.switch_mode("monthly")


@pytest.mark.sociable
def test_run_now_not_running_starts_and_adds_job(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    scheduler._is_running = False
    mock_start = Mock()
    mock_add_job = Mock()
    scheduler.scheduler.start = mock_start
    scheduler.scheduler.add_job = mock_add_job

    scheduler.run_now()

    mock_start.assert_called_once()
    # 2 jobs in start(), 1 job in run_now()
    assert mock_add_job.call_count == 3


@pytest.mark.sociable
def test_run_now_already_running(monkeypatch):
    scheduler = FeverProfileScheduler(mode="daily")
    dummy_logger = DummyLogger()
    monkeypatch.setattr("services.fever_profile_scheduler.logger", dummy_logger)

    scheduler._is_running = True
    mock_start = Mock()
    mock_add_job = Mock()
    scheduler.scheduler.start = mock_start
    scheduler.scheduler.add_job = mock_add_job

    scheduler.run_now()

    mock_start.assert_not_called()
    mock_add_job.assert_called_once()


# ---------- Global helpers ----------

@pytest.mark.sociable
def test_get_scheduler_singleton():
    from services import fever_profile_scheduler as mod
    mod._scheduler = None

    s1 = get_scheduler()
    s2 = get_scheduler()
    assert s1 is s2
    assert s1.mode == "daily"


@pytest.mark.sociable
def test_start_scheduler_sets_mode_and_starts(monkeypatch):
    from services import fever_profile_scheduler as mod
    mod._scheduler = None

    with patch(
        "services.fever_profile_scheduler.FeverProfileScheduler.start",
        new_callable=Mock,
    ) as mock_start:
        start_scheduler(mode="weekly")

    s = get_scheduler()
    assert s.mode == "weekly"
    mock_start.assert_called_once()


@pytest.mark.sociable
def test_stop_scheduler_calls_stop(monkeypatch):
    from services import fever_profile_scheduler as mod
    mod._scheduler = FeverProfileScheduler(mode="daily")

    with patch.object(mod._scheduler, "stop", new=Mock()) as mock_stop:
        stop_scheduler()
        mock_stop.assert_called_once()


@pytest.mark.sociable
def test_switch_scheduler_mode_calls_switch_mode(monkeypatch):
    from services import fever_profile_scheduler as mod
    mod._scheduler = FeverProfileScheduler(mode="daily")

    with patch.object(mod._scheduler, "switch_mode", new=Mock()) as mock_switch:
        switch_scheduler_mode("weekly")
        mock_switch.assert_called_once_with("weekly")


@pytest.mark.sociable
def test_trigger_manual_analysis_calls_run_now(monkeypatch):
    from services import fever_profile_scheduler as mod
    mod._scheduler = FeverProfileScheduler(mode="daily")

    with patch.object(mod._scheduler, "run_now", new=Mock()) as mock_run:
        trigger_manual_analysis()
        mock_run.assert_called_once()
