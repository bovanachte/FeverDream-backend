from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str #TODO: maak uw eigen .env bestand aan en zet hier uw database url in
    SECRET_KEY: str  # add to .env
    PROJECT_NAME: str

    CORS_ORIGINS: list = ["http://localhost:3000"]
    CHATBOT_API_URL: str = "http://localhost:8001"
    PORT: int = 8000

    # Firebase Admin SDK — paste service account JSON as a single-line string in .env
    FIREBASE_CREDENTIALS_JSON: str = ""

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    """
    Singleton pattern voor settings.
    Wordt maar 1x geladen dankzij lru_cache.
    """
    return Settings()


settings = get_settings()