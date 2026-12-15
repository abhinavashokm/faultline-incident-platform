from unittest.mock import AsyncMock, MagicMock

from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.main import create_app


async def test_healthz_returns_ok() -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readyz_returns_ok_when_db_succeeds() -> None:
    app = create_app()
    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(return_value=None)

    async def override_get_session() -> AsyncSession:
        return session

    app.dependency_overrides[get_session] = override_get_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    session.execute.assert_awaited_once()


async def test_readyz_returns_503_when_db_fails() -> None:
    app = create_app()
    session = MagicMock(spec=AsyncSession)
    session.execute = AsyncMock(side_effect=RuntimeError("db down"))

    async def override_get_session() -> AsyncSession:
        return session

    app.dependency_overrides[get_session] = override_get_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/readyz")

    assert response.status_code == 503
    assert "database unavailable" in response.json()["detail"]
