import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from core.dependencies import verify_firebase_token
from db.session import lifespan

from domains.parents.router import router as parents_router
from domains.children.router import router as children_router
from domains.events.router import router as events_router
from domains.sensors.router import router as sensors_router
from domains.temperature.router import router as temperature_router
from domains.parent_settings.router import router as parent_settings_router
from domains.chatbot.router import router as chatbot_router
from domains.fever_profile.router import router as fever_profile_router
from db.session import lifespan, get_db
from core.config import settings
from services.fever_profile_scheduler import start_scheduler, stop_scheduler
from domains.last_week_fever.router import router as last_week_fever_router

from domains.unlinked_children.scheduler import (
    start_cleanup_scheduler as start_unlinked_cleanup_scheduler,
    stop_cleanup_scheduler as stop_unlinked_cleanup_scheduler,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def app_lifespan(app: FastAPI):
    async with lifespan(app) as state:
        try:
            start_scheduler()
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
            stop_scheduler()
            logger.info("Fever profile scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping fever profile scheduler: {e}")

        try:
            stop_unlinked_cleanup_scheduler()
            logger.info("Unlinked children cleanup scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping unlinked children cleanup scheduler: {e}")


app = FastAPI(title=settings.PROJECT_NAME, lifespan=app_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_auth = {"dependencies": [__import__("fastapi", fromlist=["Depends"]).Depends(verify_firebase_token)]}

app.include_router(parents_router,         prefix="/api/v1", **_auth)
app.include_router(children_router,        prefix="/api/v1", **_auth)
app.include_router(events_router,          prefix="/api/v1", **_auth)
app.include_router(sensors_router,         prefix="/api/v1", **_auth)
app.include_router(temperature_router,     prefix="/api/v1", **_auth)
app.include_router(parent_settings_router, prefix="/api/v1", **_auth)
app.include_router(chatbot_router,         prefix="/api/v1", **_auth)
app.include_router(fever_profile_router,   prefix="/api/v1", **_auth)
app.include_router(last_week_fever_router, prefix="/api/v1", **_auth)


@app.get("/")
async def root():
    return {
        "message": "Fever Monitor API",
        "version": "1.0.0",
        "auth": "Firebase ID token required on all /api/v1 routes",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=settings.PORT, reload=True)