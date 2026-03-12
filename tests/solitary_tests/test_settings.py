import os

import pytest

from core.config import Settings, get_settings


@pytest.fixture(autouse=True)
def clear_settings_cache(monkeypatch):
    get_settings.cache_clear()

    for key in [
        "DATABASE_URL",
        "SECRET_KEY",
        "PROJECT_NAME",
        "CORS_ORIGINS",
        "CHATBOT_API_URL",
        "PORT",
        "FIREBASE_CREDENTIALS_JSON",
    ]:
        monkeypatch.delenv(key, raising=False)

    yield

    get_settings.cache_clear()

@pytest.mark.solitary
def test_settings_loads_required_env_vars(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/db")
    monkeypatch.setenv("SECRET_KEY", "supersecret")
    monkeypatch.setenv("PROJECT_NAME", "MyProject")

    s = Settings()

    assert s.DATABASE_URL == "postgresql://user:pass@localhost:5432/db"
    assert s.SECRET_KEY == "supersecret"
    assert s.PROJECT_NAME == "MyProject"


@pytest.mark.solitary
def test_settings_uses_defaults_for_optional_fields(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "DefaultedProject")
    for key in ["CORS_ORIGINS", "CHATBOT_API_URL", "PORT", "FIREBASE_CREDENTIALS_JSON"]:
        monkeypatch.delenv(key, raising=False)

    s = Settings()

    assert isinstance(s.CORS_ORIGINS, list)
    assert len(s.CORS_ORIGINS) > 0
    assert isinstance(s.CHATBOT_API_URL, str)
    assert isinstance(s.PORT, int)
    assert isinstance(s.FIREBASE_CREDENTIALS_JSON, str)


@pytest.mark.solitary
def test_settings_can_override_defaults_via_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "OverriddenProject")

    monkeypatch.setenv("CHATBOT_API_URL", "http://localhost:9999")
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000", "http://127.0.0.1:3000"]')
    monkeypatch.setenv("FIREBASE_CREDENTIALS_JSON", '{"type": "service_account"}')

    s = Settings()

    assert s.CHATBOT_API_URL == "http://localhost:9999"
    assert s.PORT == 9000
    assert "http://localhost:3000" in str(s.CORS_ORIGINS)
    assert "http://127.0.0.1:3000" in str(s.CORS_ORIGINS)
    assert s.FIREBASE_CREDENTIALS_JSON == '{"type": "service_account"}'

@pytest.mark.solitary
def test_settings_missing_required_database_url_raises_validation_error(monkeypatch, tmp_path):
    old_cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        for key in ["DATABASE_URL", "SECRET_KEY", "PROJECT_NAME"]:
            monkeypatch.delenv(key, raising=False)

        with pytest.raises(Exception):
            Settings()
    finally:
        os.chdir(old_cwd)


@pytest.mark.solitary
def test_settings_missing_required_secret_key_raises_validation_error(monkeypatch, tmp_path):
    old_cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
        monkeypatch.setenv("PROJECT_NAME", "MyProject")
        monkeypatch.delenv("SECRET_KEY", raising=False)

        with pytest.raises(Exception):
            Settings()
    finally:
        os.chdir(old_cwd)


@pytest.mark.solitary
def test_settings_missing_required_project_name_raises_validation_error(monkeypatch, tmp_path):
    old_cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
        monkeypatch.setenv("SECRET_KEY", "secret")
        monkeypatch.delenv("PROJECT_NAME", raising=False)

        with pytest.raises(Exception):
            Settings()
    finally:
        os.chdir(old_cwd)


@pytest.mark.solitary
def test_settings_invalid_port_type_raises_validation_error(monkeypatch, tmp_path):
    old_cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
        monkeypatch.setenv("SECRET_KEY", "secret")
        monkeypatch.setenv("PROJECT_NAME", "MyProject")
        monkeypatch.setenv("PORT", "not-an-int")

        with pytest.raises(Exception):
            Settings()
    finally:
        os.chdir(old_cwd)


@pytest.mark.solitary
def test_settings_respects_env_file_config(monkeypatch, tmp_path):
    env_path = tmp_path / ".env"
    env_path.write_text(
        "DATABASE_URL=sqlite:///tmp.db\n"
        "SECRET_KEY=from_env_file\n"
        "PROJECT_NAME=FromEnvFile\n"
    )

    old_cwd = os.getcwd()
    os.chdir(tmp_path)

    try:
        s = Settings()
        assert s.DATABASE_URL == "sqlite:///tmp.db"
        assert s.SECRET_KEY == "from_env_file"
        assert s.PROJECT_NAME == "FromEnvFile"
    finally:
        os.chdir(old_cwd)

@pytest.mark.solitary
def test_get_settings_returns_settings_instance(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "MyProject")

    s = get_settings()

    assert isinstance(s, Settings)


@pytest.mark.solitary
def test_get_settings_is_singleton(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "MyProject")

    s1 = get_settings()
    s2 = get_settings()

    assert s1 is s2


@pytest.mark.solitary
def test_get_settings_cache_does_not_change_after_env_update(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "MyProject")

    s1 = get_settings()
    assert s1.PROJECT_NAME == "MyProject"

    monkeypatch.setenv("PROJECT_NAME", "NewName")

    s2 = get_settings()

    assert s2 is s1
    assert s2.PROJECT_NAME == "MyProject"


@pytest.mark.solitary
def test_get_settings_cache_clear_allows_reloading(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("SECRET_KEY", "secret")
    monkeypatch.setenv("PROJECT_NAME", "FirstName")

    s1 = get_settings()
    assert s1.PROJECT_NAME == "FirstName"

    get_settings.cache_clear()
    monkeypatch.setenv("PROJECT_NAME", "SecondName")

    s2 = get_settings()

    assert s2 is not s1
    assert s2.PROJECT_NAME == "SecondName"
