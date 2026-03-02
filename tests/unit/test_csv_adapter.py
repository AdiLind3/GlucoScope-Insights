# -*- coding: utf-8 -*-
"""TDD tests for CsvAdapter — wraps parse_tandem_csv into DataSourceAdapter interface."""
from pathlib import Path

import pytest

from src.services.adapters.csv_adapter import CsvAdapter
from src.services.data_source_base import SyncResult
from src.database.connection import init_db
from tests.conftest import (
    EXPECTED_CGM_COUNT,
    EXPECTED_BOLUS_COUNT,
)


class TestCsvAdapterConfiguration:
    def test_is_configured_true_when_path_exists(self, tandem_csv_file: Path) -> None:
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        assert adapter.is_configured() is True

    def test_is_configured_false_when_path_missing(self, tmp_path: Path) -> None:
        adapter = CsvAdapter(csv_path=tmp_path / "nonexistent.csv")
        assert adapter.is_configured() is False

    def test_source_name(self, tandem_csv_file: Path) -> None:
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        assert adapter.source_name == "csv"


class TestCsvAdapterConnection:
    @pytest.mark.asyncio
    async def test_connection_true_for_valid_csv(self, tandem_csv_file: Path) -> None:
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        assert await adapter.test_connection() is True

    @pytest.mark.asyncio
    async def test_connection_false_for_missing_file(self, tmp_path: Path) -> None:
        adapter = CsvAdapter(csv_path=tmp_path / "missing.csv")
        assert await adapter.test_connection() is False


class TestCsvAdapterSync:
    @pytest.mark.asyncio
    async def test_sync_returns_sync_result(
        self, tandem_csv_file: Path, temp_db_path: Path
    ) -> None:
        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        result = await adapter.sync(db_path=temp_db_path)
        assert isinstance(result, SyncResult)
        assert result.source == "csv"

    @pytest.mark.asyncio
    async def test_sync_correct_cgm_count(
        self, tandem_csv_file: Path, temp_db_path: Path
    ) -> None:
        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        result = await adapter.sync(db_path=temp_db_path)
        assert result.cgm_count == EXPECTED_CGM_COUNT

    @pytest.mark.asyncio
    async def test_sync_correct_bolus_count(
        self, tandem_csv_file: Path, temp_db_path: Path
    ) -> None:
        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        result = await adapter.sync(db_path=temp_db_path)
        assert result.bolus_count == EXPECTED_BOLUS_COUNT

    @pytest.mark.asyncio
    async def test_sync_status_success(
        self, tandem_csv_file: Path, temp_db_path: Path
    ) -> None:
        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        result = await adapter.sync(db_path=temp_db_path)
        assert result.status == "success"
        assert result.error is None

    @pytest.mark.asyncio
    async def test_sync_idempotent_second_call_adds_zero_rows(
        self, tandem_csv_file: Path, temp_db_path: Path
    ) -> None:
        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        await adapter.sync(db_path=temp_db_path)
        result2 = await adapter.sync(db_path=temp_db_path)
        assert result2.cgm_count == 0
        assert result2.bolus_count == 0
        assert result2.status == "success"

    @pytest.mark.asyncio
    async def test_sync_missing_file_returns_error(self, temp_db_path: Path) -> None:
        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=temp_db_path.parent / "no_file.csv")
        result = await adapter.sync(db_path=temp_db_path)
        assert result.status == "error"
        assert result.error is not None
        assert result.cgm_count == 0

    @pytest.mark.asyncio
    async def test_sync_updates_sync_metadata(
        self, tandem_csv_file: Path, temp_db_path: Path
    ) -> None:
        import sqlite3

        init_db(temp_db_path)
        adapter = CsvAdapter(csv_path=tandem_csv_file)
        await adapter.sync(db_path=temp_db_path)

        with sqlite3.connect(temp_db_path) as conn:
            row = conn.execute(
                "SELECT source, last_sync_status FROM sync_metadata WHERE source = 'csv'"
            ).fetchone()
        assert row is not None
        assert row[1] == "success"
