from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str #TODO: BO maak uw eigen .env bestand aan en zet hier uw database url in
    SECRET_KEY: str = "your-secret-key"  # Change later and add to .env
    PROJECT_NAME: str = "FeverDream Backend"

    # TODO: CORS_ORIGINS settings


    class Config:
        env_file = ".env"



@lru_cache()
def get_settings() -> Settings:
    """
    Singleton pattern voor settings.
    Wordt maar 1x geladen dankzij lru_cache.
    """
    return Settings()