# -*- coding: utf-8 -*-
"""TDD tests for DataSourceAdapter ABC and SyncResult dataclass."""
from pathlib import Path
from datetime import datetime, timezone

import pytest

from src.services.data_source_base import DataSourceAdapter, SyncResult


class TestSyncResult:
    def test_default_status_is_success(self) -> None:
        result = SyncResult(source="test")
        assert result.status == "success"

    def test_default_error_is_none(self) -> None:
        result = SyncResult(source="test")
        assert result.error is None

    def test_default_cgm_count_is_zero(self) -> None:
        result = SyncResult(source="test")
        assert result.cgm_count == 0

    def test_partial_status_is_set(self) -> None:
        result = SyncResult(source="test", status="partial", error="basal fetch failed")
        assert result.status == "partial"

    def test_error_status_is_set(self) -> None:
        result = SyncResult(source="tandem", status="error", error="login failed")
        assert result.status == "error"

    def test_profile_updated_can_be_true(self) -> None:
        result = SyncResult(source="nightscout", profile_updated=True)
        assert result.profile_updated is True

    def test_default_latest_reading_ts_is_none(self) -> None:
        result = SyncResult(source="test")
        assert result.latest_reading_ts is None

    def test_latest_reading_ts_is_preserved(self) -> None:
        ts = datetime(2020, 1, 1, 8, 5, 0, tzinfo=timezone.utc)
        result = SyncResult(source="test", latest_reading_ts=ts)
        assert result.latest_reading_ts == ts


class TestDataSourceAdapterABC:
    def test_cannot_instantiate_directly(self) -> None:
        with pytest.raises(TypeError):
            DataSourceAdapter()  # type: ignore[abstract]

    def test_concrete_subclass_must_implement_all_methods(self) -> None:
        class IncompleteAdapter(DataSourceAdapter):
            source_name = "incomplete"
            # missing: sync, test_connection, is_configured

        with pytest.raises(TypeError):
            IncompleteAdapter()  # type: ignore[abstract]

    def test_valid_concrete_subclass_instantiates(self) -> None:
        class MinimalAdapter(DataSourceAdapter):
            source_name = "minimal"

            async def sync(
                self, db_path: Path, since: datetime | None = None
            ) -> SyncResult:
                return SyncResult(source=self.source_name)

            async def test_connection(self) -> bool:
                return True

            def is_configured(self) -> bool:
                return True

        adapter = MinimalAdapter()
        assert adapter.source_name == "minimal"
