# -*- coding: utf-8 -*-
"""TDD tests for DataSourceAdapter ABC and SyncResult dataclass."""
from pathlib import Path
from datetime import datetime

import pytest

from src.services.data_source_base import DataSourceAdapter, SyncResult


class TestSyncResult:
    def test_defaults(self) -> None:
        result = SyncResult(source="test")
        assert result.cgm_count == 0
        assert result.bolus_count == 0
        assert result.basal_count == 0
        assert result.profile_updated is False
        assert result.status == "success"
        assert result.error is None

    def test_partial_status(self) -> None:
        result = SyncResult(source="test", status="partial", error="basal fetch failed")
        assert result.status == "partial"
        assert result.error == "basal fetch failed"

    def test_error_status(self) -> None:
        result = SyncResult(source="tandem", status="error", error="login failed")
        assert result.source == "tandem"
        assert result.status == "error"
        assert result.cgm_count == 0

    def test_all_counts(self) -> None:
        result = SyncResult(
            source="nightscout",
            cgm_count=10,
            bolus_count=5,
            basal_count=3,
            profile_updated=True,
            status="success",
        )
        assert result.cgm_count == 10
        assert result.bolus_count == 5
        assert result.basal_count == 3
        assert result.profile_updated is True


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
        assert adapter.is_configured() is True
