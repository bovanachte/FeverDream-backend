import pytest
from httpx import AsyncClient
from app.main import app

@pytest.mark.anyio   # or @pytest.mark.asyncio
async def test_db_endpoint():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        response = await ac.get("/test-db")
    assert response.status_code == 200
    assert response.json() == {"status": 1}
