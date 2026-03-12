from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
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
    return Settings()


settings = get_settings()