from pydantic_settings import BaseSettings
from pydantic import EmailStr


class Settings(BaseSettings):
    DATABASE_URL: str = (
        "postgresql+asyncpg://user:password@localhost:5432/backend_app"
    )
    SECRET_KEY: str = "your-secret-key"  # Change later
    PROJECT_NAME: str = "FeverDream Backend"

    class Config:
        env_file = ".env"


settings = Settings()
