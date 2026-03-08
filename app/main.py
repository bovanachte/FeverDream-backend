import pytest
from fastapi import FastAPI, Depends
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.cors import CORSMiddleware

from app.domains.parents.router import router as parents_router
from app.domains.children.router import router as children_router
from app.domains.events.router import router as events_router
from app.domains.sensors.router import router as sensors_router
from app.domains.temperature.router import router as temperature_router
from app.db.session import lifespan, get_db  # Importeer dependencies
from app.core.config import settings
from app.domains.chatbot.router import router as chatbot_router
from app.domains.parent_settings.router import router as parent_settings_router
from app.domains.fever_profile.router import router as fever_profile_router


@asynccontextmanager
async def app_lifespan(app: FastAPI):
    async with lifespan(app) as state:
        yield state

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



if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.PORT,
        reload=True
    )
