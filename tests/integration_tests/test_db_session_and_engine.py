import pytest
from unittest.mock import AsyncMock, Mock

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from core.config import settings
from db.session import get_engine, get_sessionmaker, get_db  # pas pad aan


# ---------- get_engine ----------

@pytest.mark.integration
def test_get_engine_builds_asyncpg_url_for_postgres():
    """
    Als DATABASE_URL met 'postgresql://' begint, moet get_engine
    een asyncpg-URL gebruiken. Voor andere DB-types testen we alleen het type.
    """
    eng = get_engine()
    assert isinstance(eng, AsyncEngine)

    url = settings.DATABASE_URL
    if url.startswith("postgresql://"):
        assert str(eng.url).startswith("postgresql+asyncpg://")


# ---------- get_sessionmaker ----------

@pytest.mark.integration
def test_get_sessionmaker_returns_callable():
    """
    get_sessionmaker moet een callable teruggeven die AsyncSession-instances oplevert,
    maar we testen dat zonder een echte DB-verbinding op te zetten.
    """
    eng = get_engine()
    SessionLocal = get_sessionmaker(eng)

    assert callable(SessionLocal)


# ---------- get_db dependency (met mocks) ----------

@pytest.mark.integration
@pytest.mark.anyio
async def test_get_db_yields_session_and_commits_on_success(monkeypatch):
    """
    Happy path: als er geen exception wordt gegooid in de route-handler,
    moet get_db commit aanroepen en de sessie sluiten.
    Dit testen we met een volledig gemockte sessionmaker en session.
    """
    fake_session = AsyncMock(spec=AsyncSession)
    fake_session.commit = AsyncMock()
    fake_session.rollback = AsyncMock()
    fake_session.close = AsyncMock()

    class DummySessionCtx:
        async def __aenter__(self):
            return fake_session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def fake_get_engine():
        return Mock(spec=AsyncEngine)

    def fake_get_sessionmaker(engine):
        # retourneert een factory die onze DummySessionCtx teruggeeft
        return lambda: DummySessionCtx()

    monkeypatch.setattr("db.session.get_engine", fake_get_engine)
    monkeypatch.setattr("db.session.get_sessionmaker", fake_get_sessionmaker)

    agen = get_db()
    # Eerste next → yield van session
    session = await agen.__anext__()
    assert session is fake_session

    # Simuleer succesvolle route-handler (geen exception)
    # Laat de generator netjes aflopen
    with pytest.raises(StopAsyncIteration):
        await agen.__anext__()

    fake_session.commit.assert_awaited_once()
    fake_session.rollback.assert_not_awaited()
    fake_session.close.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_db_rolls_back_on_exception(monkeypatch):
    """
    Sad path: als er een exception optreedt in de route-handler,
    moet get_db rollback i.p.v. commit aanroepen, en daarna sluiten.
    """
    fake_session = AsyncMock(spec=AsyncSession)
    fake_session.commit = AsyncMock()
    fake_session.rollback = AsyncMock()
    fake_session.close = AsyncMock()

    class DummySessionCtx:
        async def __aenter__(self):
            return fake_session

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def fake_get_engine():
        return Mock(spec=AsyncEngine)

    def fake_get_sessionmaker(engine):
        return lambda: DummySessionCtx()

    monkeypatch.setattr("db.session.get_engine", fake_get_engine)
    monkeypatch.setattr("db.session.get_sessionmaker", fake_get_sessionmaker)

    agen = get_db()
    session = await agen.__anext__()
    assert session is fake_session

    # Simuleer een exception in de route-handler door athrow te gebruiken
    with pytest.raises(RuntimeError):
        await agen.athrow(RuntimeError("boom"))

    fake_session.commit.assert_not_awaited()
    fake_session.rollback.assert_awaited_once()
    fake_session.close.assert_awaited_once()


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_db_returns_new_session_each_time(monkeypatch):
    """
    Edge: elke aanroep van get_db moet een nieuwe sessie opleveren.
    """
    fake_session1 = AsyncMock(spec=AsyncSession)
    fake_session2 = AsyncMock(spec=AsyncSession)

    class DummySessionCtx1:
        async def __aenter__(self):
            return fake_session1

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class DummySessionCtx2:
        async def __aenter__(self):
            return fake_session2

        async def __aexit__(self, exc_type, exc, tb):
            return False

    def fake_get_engine():
        return Mock(spec=AsyncEngine)

    # Sessionmaker die afwisselend twee verschillende contextmanagers teruggeeft
    ctxs = [DummySessionCtx1(), DummySessionCtx2()]

    def fake_get_sessionmaker(engine):
        def factory():
            return ctxs.pop(0)
        return factory

    monkeypatch.setattr("db.session.get_engine", fake_get_engine)
    monkeypatch.setattr("db.session.get_sessionmaker", fake_get_sessionmaker)

    agen1 = get_db()
    agen2 = get_db()

    s1 = await agen1.__anext__()
    s2 = await agen2.__anext__()

    assert s1 is fake_session1
    assert s2 is fake_session2

    with pytest.raises(StopAsyncIteration):
        await agen1.__anext__()
    with pytest.raises(StopAsyncIteration):
        await agen2.__anext__()
