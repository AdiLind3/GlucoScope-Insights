# -*- coding: utf-8 -*-
import pytest
import aiosqlite
from pathlib import Path
from src.database.connection import init_db


@pytest.mark.asyncio
async def test_meal_logs_table_exists(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='meal_logs'"
        ) as cur:
            row = await cur.fetchone()
    assert row is not None


@pytest.mark.asyncio
async def test_meal_logs_has_foods_json_column(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("PRAGMA table_info(meal_logs)") as cur:
            columns = [row[1] async for row in cur]
    assert "foods_json" in columns
