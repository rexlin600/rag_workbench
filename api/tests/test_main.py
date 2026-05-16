import asyncio
from unittest.mock import AsyncMock, patch


def test_lifespan_initializes_tables_when_database_is_available(monkeypatch):
    from src.main import app, lifespan

    monkeypatch.setenv("TESTING", "false")

    check_db_connection = AsyncMock(return_value=True)
    init_db = AsyncMock()
    close_database = AsyncMock()

    async def _run():
        with patch("src.main.check_db_connection", check_db_connection), \
             patch("src.main.init_db", init_db), \
             patch("src.main.close_database", close_database):
            async with lifespan(app):
                pass

    asyncio.run(_run())

    check_db_connection.assert_awaited_once()
    init_db.assert_awaited_once()
    close_database.assert_awaited_once()
