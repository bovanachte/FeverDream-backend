# app/main.py
import logging
from fastapi import FastAPI
from contextlib import asynccontextmanager
from starlette.middleware.cors import CORSMiddleware

from app.domains.parents.router import router as parents_router
from app.domains.children.router import router as children_router
from app.domains.events.router import router as events_router
from app.domains.sensors.router import router as sensors_router
from app.domains.temperature.router import router as temperature_router
from app.domains.parent_settings.router import router as parent_settings_router
from app.domains.chatbot.router import router as chatbot_router
from app.domains.fever_profile.router import router as fever_profile_router
from app.db.session import lifespan, get_db
from app.core.config import settings
from app.services.fever_profile_scheduler import start_scheduler, stop_scheduler
from app.domains.last_week_fever.router import router as last_week_fever_router

from app.domains.unlinked_children.scheduler import start_cleanup_scheduler as start_unlinked_cleanup_scheduler, stop_cleanup_scheduler as stop_unlinked_cleanup_scheduler


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    async with lifespan(app) as state:
        try:
            start_unlinked_cleanup_scheduler()
            logger.info("Fever profile scheduler started")
        except Exception as e:
            logger.error(f"Failed to start fever profile scheduler: {e}")

        try:
            start_unlinked_cleanup_scheduler()
            logger.info("Unlinked children cleanup scheduler started")
        except Exception as e:
            logger.error(f"Failed to start unlinked children cleanup scheduler: {e}")

        yield state

        try:
            stop_unlinked_cleanup_scheduler()
            logger.info("Fever profile scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping fever profile scheduler: {e}")

        try:
            stop_unlinked_cleanup_scheduler()
            logger.info("Unlinked children cleanup scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping unlinked children cleanup scheduler: {e}")


app = FastAPI(
    title=settings.PROJECT_NAME,
    lifespan=app_lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(parents_router, prefix="/api/v1")
app.include_router(children_router, prefix="/api/v1")
app.include_router(events_router, prefix="/api/v1")
app.include_router(sensors_router, prefix="/api/v1")
app.include_router(temperature_router, prefix="/api/v1")
app.include_router(parent_settings_router, prefix="/api/v1")
app.include_router(chatbot_router, prefix="/api/v1")
app.include_router(fever_profile_router, prefix="/api/v1")
app.include_router(last_week_fever_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "message": "Fever Monitor API",
        "version": "1.0.0",
        "schedulers": {
            "fever_profile_analysis": "active",
            "unlinked_children_cleanup": "active"
        }
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=True
    )