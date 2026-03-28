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


@pytest.mark.asyncio
async def test_meal_logs_required_columns_present(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("PRAGMA table_info(meal_logs)") as cur:
            columns = [row[1] async for row in cur]
    assert "logged_at" in columns


@pytest.mark.asyncio
async def test_meal_logs_source_column_present(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        async with db.execute("PRAGMA table_info(meal_logs)") as cur:
            columns = [row[1] async for row in cur]
    assert "source" in columns


@pytest.mark.asyncio
async def test_meal_logs_total_carbs_round_trips(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "INSERT INTO meal_logs (logged_at, total_carbs_g, source, foods_json) VALUES (?, ?, ?, ?)",
            ("2026-01-01T12:00:00+00:00", 43.1, "manual", "[]"),
        )
        await db.commit()
        async with db.execute("SELECT total_carbs_g FROM meal_logs") as cur:
            row = await cur.fetchone()
    assert row[0] == 43.1


@pytest.mark.asyncio
async def test_meal_logs_photo_data_nullable(tmp_path: Path) -> None:
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    async with aiosqlite.connect(db_path) as db:
        await db.execute(
            "INSERT INTO meal_logs (logged_at, total_carbs_g, source, foods_json, photo_data) VALUES (?, ?, ?, ?, ?)",
            ("2026-01-01T12:00:00+00:00", 43.1, "manual", "[]", None),
        )
        await db.commit()
    # no exception = photo_data is nullable
    assert True
