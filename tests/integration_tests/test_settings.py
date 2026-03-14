import pytest
from pydantic import ValidationError

from core.config import Settings, get_settings


# Helper om de lru_cache van get_settings te resetten tussen tests
@pytest.fixture(autouse=True)
def clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------- Happy paths ----------

@pytest.mark.integration
def test_settings_loads_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    monkeypatch.setenv("SECRET_KEY", "supersecret")
    monkeypatch.setenv("PROJECT_NAME", "MyProject")

    s = Settings()

    assert s.DATABASE_URL == "postgresql://user:pass@localhost:5432/db"
    assert s.SECRET_KEY == "supersecret"
    assert s.PROJECT_NAME == "MyProject"


@pytest.mark.integration
def test_settings_uses_defaults_for_optional_fields(monkeypatch):
    # Alleen verplichte velden zetten; overige laten we aan defaults of .env over
    monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "TestProject")

    s = Settings()

    # We verifiëren alleen types, niet concrete waarden (die kunnen uit jouw .env komen)
    assert isinstance(s.CORS_ORIGINS, list)
    assert isinstance(s.CHATBOT_API_URL, str)
    assert isinstance(s.PORT, int)
    assert isinstance(s.FIREBASE_CREDENTIALS_JSON, str)


@pytest.mark.integration
def test_get_settings_uses_lru_cache(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///first.db")
    monkeypatch.setenv("SECRET_KEY", "first")
    monkeypatch.setenv("PROJECT_NAME", "FirstProject")

    s1 = get_settings()
    s2 = get_settings()

    # Zelfde object (door @lru_cache)
    assert s1 is s2
    assert s1.DATABASE_URL == "sqlite:///first.db"


# ---------- Sad / realistic paths ----------

@pytest.mark.integration
def test_settings_reads_required_fields_from_env_file_or_env(monkeypatch):
    """
    In jouw project is er al een .env met verplichte velden.
    Deze test controleert dat Settings die velden invult, ook als
    we ze niet opnieuw via monkeypatch zetten.
    """
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("PROJECT_NAME", raising=False)

    s = Settings()

    assert isinstance(s.DATABASE_URL, str) and s.DATABASE_URL
    assert isinstance(s.SECRET_KEY, str) and s.SECRET_KEY
    assert isinstance(s.PROJECT_NAME, str) and s.PROJECT_NAME


@pytest.mark.integration
def test_settings_invalid_port_type_from_env(monkeypatch):
    # Pydantic zal proberen PORT naar int te casten; een niet-numerieke string moet falen
    monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "TestProject")
    monkeypatch.setenv("PORT", "not-an-int")

    with pytest.raises(ValidationError):
        Settings()


# ---------- Edge cases ----------

@pytest.mark.integration
def test_settings_env_overrides_custom_env_file(monkeypatch, tmp_path):
    """
    Edge: waarden in echte environment moeten voorrang krijgen op een expliciet
    meegegeven _env_file. Zo test je Pydantic's prioriteit van bronnen.
    """
    # Maak een tijdelijke .env file met andere waarden
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite:///from_env_file.db\n"
        "SECRET_KEY=from_env_file\n"
        "PROJECT_NAME=FromEnvFile\n"
    )

    # Zet andere waarden in echte env → moeten deze overschrijven
    monkeypatch.setenv("DATABASE_URL", "sqlite:///from_env.db")
    monkeypatch.setenv("SECRET_KEY", "from_env")
    monkeypatch.setenv("PROJECT_NAME", "FromEnv")

    s = Settings(_env_file=str(env_file))

    assert s.DATABASE_URL == "sqlite:///from_env.db"
    assert s.SECRET_KEY == "from_env"
    assert s.PROJECT_NAME == "FromEnv"


@pytest.mark.integration
def test_get_settings_respects_first_call(monkeypatch):
    """
    Edge: omdat get_settings gecached is, blijven waarden van de eerste call gelden,
    zelfs als de omgeving daarna verandert.
    """
    monkeypatch.setenv("DATABASE_URL", "sqlite:///first.db")
    monkeypatch.setenv("SECRET_KEY", "first")
    monkeypatch.setenv("PROJECT_NAME", "First")

    s1 = get_settings()

    # Omgeving wijzigen
    monkeypatch.setenv("DATABASE_URL", "sqlite:///second.db")
    monkeypatch.setenv("SECRET_KEY", "second")
    monkeypatch.setenv("PROJECT_NAME", "Second")

    s2 = get_settings()

    # Nog steeds de eerste waarden, want lru_cache
    assert s1 is s2
    assert s2.DATABASE_URL == "sqlite:///first.db"
    assert s2.SECRET_KEY == "first"
    assert s2.PROJECT_NAME == "First"


@pytest.mark.integration
def test_get_settings_after_cache_clear_reads_new_env(monkeypatch):
    """
    Edge: na cache_clear() moet get_settings opnieuw de omgeving lezen.
    """
    monkeypatch.setenv("DATABASE_URL", "sqlite:///first.db")
    monkeypatch.setenv("SECRET_KEY", "first")
    monkeypatch.setenv("PROJECT_NAME", "First")

    s1 = get_settings()
    assert s1.DATABASE_URL == "sqlite:///first.db"

    # Omgeving wijzigen
    monkeypatch.setenv("DATABASE_URL", "sqlite:///second.db")
    monkeypatch.setenv("SECRET_KEY", "second")
    monkeypatch.setenv("PROJECT_NAME", "Second")

    # Cache legen en opnieuw ophalen
    get_settings.cache_clear()
    s2 = get_settings()

    assert s2.DATABASE_URL == "sqlite:///second.db"
    assert s2.SECRET_KEY == "second"
    assert s2.PROJECT_NAME == "Second"
    assert s1 is not s2  # nieuw Settings-object


@pytest.mark.integration
def test_settings_firebase_json_is_string(monkeypatch):
    """
    Edge: FIREBASE_CREDENTIALS_JSON mag leeg zijn of een JSON string;
    hier checken we alleen het type.
    """
    monkeypatch.setenv("DATABASE_URL", "sqlite:///test.db")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "TestProject")
    # Laat FIREBASE_CREDENTIALS_JSON zoals in jouw echte .env of unset:
    monkeypatch.delenv("FIREBASE_CREDENTIALS_JSON", raising=False)

    s = Settings()

    assert isinstance(s.FIREBASE_CREDENTIALS_JSON, str)
