from fastapi import FastAPI, Depends
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.cors import CORSMiddleware

from app.domains.parents.router import router as parents_router
from app.db.session import lifespan, get_db  # Importeer dependencies

@asynccontextmanager
async def app_lifespan(app: FastAPI):
    async with lifespan(app) as state:
        yield state

app = FastAPI(title="FeverDream Backend", lifespan=app_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8080", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(parents_router, prefix="/api/v1")

# Test endpoint
@app.get("/test-db")
async def test_db(db: AsyncSession = Depends(get_db)):
    from sqlalchemy import text
    result = await db.execute(text("SELECT 1"))
    return {"status": result.scalar()}
