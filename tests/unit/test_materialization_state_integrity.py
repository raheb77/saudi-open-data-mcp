"""Regression tests for snapshot promotion and materialization state integrity."""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from saudi_open_data_mcp.connectors.base import RawPayload
from saudi_open_data_mcp.connectors.resolver import SourceConnectorResolver
from saudi_open_data_mcp.normalization.pipeline import NormalizationPipelineStatus
from saudi_open_data_mcp.registry.bootstrap import bootstrap_registry
from saudi_open_data_mcp.registry.models import DatasetHealthStatus
from saudi_open_data_mcp.registry.repository import RegistryRepository
from saudi_open_data_mcp.storage.freshness import SnapshotFreshnessStatus
from saudi_open_data_mcp.storage.snapshots import SnapshotStore
from saudi_open_data_mcp.tools import materialize as materialize_module
from saudi_open_data_mcp.tools.materialize import (
    HotSetMaterializationStatus,
    HotSetMaterializationTool,
)
from saudi_open_data_mcp.tools.preview import (
    DatasetPreviewTool,
    PreviewFailureStage,
    PreviewStatus,
)
from saudi_open_data_mcp.tools.query import (
    DatasetQueryStatus,
    DatasetQueryTool,
)
from saudi_open_data_mcp.tools.result_metadata import ResultDegradationReason

DATASET_ID = "sama-deposits-core"
SOURCE = "sama"
SOURCE_LOCATOR = "report.aspx?cid=55"
REFERENCE_TIME = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
GENERATION_A_TIME = datetime(2025, 12, 1, 0, 0, tzinfo=UTC)
GENERATION_A_BODY = {
    "rows": [
        {
            "month": "2025-12",
            "series": "Demand Deposits",
            "value": "123,400.50",
        }
    ]
}
GENERATION_A_CANONICAL_FIELDS = {
    "observation_month": "2025-12",
    "deposit_category_code": "demand_deposits",
    "deposit_category_name": "Demand Deposits",
    "related_monetary_aggregate_code": "m1",
    "related_monetary_aggregate_name": "M1",
    "amount_sar": 123400.5,
    "source_locator": SOURCE_LOCATOR,
    "source_url": (
        "https://www.sama.gov.sa/en-US/EconomicReports/Pages/"
        f"{SOURCE_LOCATOR}"
    ),
    "source_series_name": "Demand Deposits",
    "source_observation_month_text": "2025-12",
}


class _Connector:
    def __init__(self, payload: RawPayload) -> None:
        self.payload = payload
        self.calls: list[str] = []

    async def fetch_dataset_payload(self, dataset_id: str) -> RawPayload:
        self.calls.append(dataset_id)
        return self.payload


def _repository(tmp_path: Path) -> RegistryRepository:
    repository = RegistryRepository(tmp_path / "registry.sqlite")
    bootstrap_registry(repository)
    return repository


def _payload(*, body: object) -> RawPayload:
    return RawPayload(
        source=SOURCE,
        dataset_id=SOURCE_LOCATOR,
        content={
            "url": (
                "https://www.sama.gov.sa/en-US/EconomicReports/Pages/"
                f"{SOURCE_LOCATOR}"
            ),
            "status_code": 200,
            "content_type": "application/json",
            "body": body,
        },
    )


def _failed_normalization_payload() -> RawPayload:
    return RawPayload(
        source=SOURCE,
        dataset_id=SOURCE_LOCATOR,
        content={
            "url": (
                "https://www.sama.gov.sa/en-US/EconomicReports/Pages/"
                f"{SOURCE_LOCATOR}"
            ),
            "status_code": 200,
            "content_type": "application/json",
        },
    )


def _seed_generation_a(store: SnapshotStore) -> Path:
    path = store.write_snapshot(_payload(body=GENERATION_A_BODY))
    timestamp = GENERATION_A_TIME.timestamp()
    os.utime(path, (timestamp, timestamp))
    return path


def _audit_event(
    caplog: pytest.LogCaptureFixture,
    event_name: str,
) -> dict[str, object]:
    for record in caplog.records:
        try:
            payload = json.loads(record.getMessage())
        except json.JSONDecodeError:
            continue
        if payload.get("event") == event_name:
            return payload
    raise AssertionError(f"audit event not found: {event_name}")


def _select_only_target_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        materialize_module,
        "_selected_dataset_ids",
        lambda include_optional: (DATASET_ID,),
    )


@pytest.mark.asyncio
async def test_failed_normalization_without_previous_snapshot_is_a_failed_materialization(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed candidate must not become the first active serving snapshot."""

    _select_only_target_dataset(monkeypatch)
    caplog.set_level(logging.INFO)
    repository = _repository(tmp_path)
    store = SnapshotStore(tmp_path / "snapshots")
    connector = _Connector(_failed_normalization_payload())
    tool = HotSetMaterializationTool(
        repository,
        SourceConnectorResolver({SOURCE: connector}),
        store,
    )

    result = await tool.materialize_hot_set(reference_time=REFERENCE_TIME)

    dataset_result = result.results[0]
    health = repository.get_health(DATASET_ID)
    audit = _audit_event(caplog, "audit.materialize_hot_set")
    observed = {
        "dataset_status": dataset_result.status.value,
        "materialized_count": result.materialized_count,
        "failed_count": result.failed_count,
        "audit_status": audit["result_status"],
        "audit_failure_stages": audit["failure_stages"],
        "failure_stage": (
            dataset_result.failure_stage.value
            if dataset_result.failure_stage is not None
            else None
        ),
        "health_status": health.health_status.value if health is not None else None,
        "snapshot_exists": store.snapshot_exists(SOURCE, SOURCE_LOCATOR),
    }
    assert observed == {
        "dataset_status": HotSetMaterializationStatus.FAILED.value,
        "materialized_count": 0,
        "failed_count": 1,
        "audit_status": "failed",
        "audit_failure_stages": ["normalization"],
        "failure_stage": "normalization",
        "health_status": DatasetHealthStatus.DEGRADED.value,
        "snapshot_exists": False,
    }


@pytest.mark.asyncio
async def test_failed_materialization_refresh_preserves_generation_a_and_degrades_health(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed generation B must not replace the last successful generation A."""

    _select_only_target_dataset(monkeypatch)
    caplog.set_level(logging.INFO)
    repository = _repository(tmp_path)
    store = SnapshotStore(tmp_path / "snapshots")
    generation_a_path = _seed_generation_a(store)
    connector = _Connector(_failed_normalization_payload())
    tool = HotSetMaterializationTool(
        repository,
        SourceConnectorResolver({SOURCE: connector}),
        store,
    )

    result = await tool.materialize_hot_set(reference_time=REFERENCE_TIME)

    dataset_result = result.results[0]
    active_payload = store.read_snapshot(SOURCE, SOURCE_LOCATOR)
    query_result = DatasetQueryTool(repository, store).query_dataset(DATASET_ID)
    health = repository.get_health(DATASET_ID)
    audit = _audit_event(caplog, "audit.materialize_hot_set")
    observed = {
        "dataset_status": dataset_result.status.value,
        "materialized_count": result.materialized_count,
        "failed_count": result.failed_count,
        "audit_status": audit["result_status"],
        "audit_failure_stages": audit["failure_stages"],
        "failure_stage": (
            dataset_result.failure_stage.value
            if dataset_result.failure_stage is not None
            else None
        ),
        "health_status": health.health_status.value if health is not None else None,
        "active_body": active_payload.content.get("body"),
        "active_modified_at": datetime.fromtimestamp(
            generation_a_path.stat().st_mtime,
            tz=UTC,
        ),
        "query_status": query_result.status.value,
        "query_records": tuple(record.fields for record in query_result.matched_records),
    }
    assert observed == {
        "dataset_status": HotSetMaterializationStatus.FAILED.value,
        "materialized_count": 0,
        "failed_count": 1,
        "audit_status": "failed",
        "audit_failure_stages": ["normalization"],
        "failure_stage": "normalization",
        "health_status": DatasetHealthStatus.DEGRADED.value,
        "active_body": GENERATION_A_BODY,
        "active_modified_at": GENERATION_A_TIME,
        "query_status": DatasetQueryStatus.SUCCESS.value,
        "query_records": (GENERATION_A_CANONICAL_FIELDS,),
    }


@pytest.mark.asyncio
async def test_limited_normalization_is_materialized_success_with_degraded_health(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """LIMITED remains servable but must not report full operational health."""

    _select_only_target_dataset(monkeypatch)
    caplog.set_level(logging.INFO)
    repository = _repository(tmp_path)
    store = SnapshotStore(tmp_path / "snapshots")
    connector = _Connector(_payload(body={"summary": {"count": 1}}))
    tool = HotSetMaterializationTool(
        repository,
        SourceConnectorResolver({SOURCE: connector}),
        store,
    )

    result = await tool.materialize_hot_set(reference_time=REFERENCE_TIME)

    dataset_result = result.results[0]
    health = repository.get_health(DATASET_ID)
    audit = _audit_event(caplog, "audit.materialize_hot_set")
    assert dataset_result.status is HotSetMaterializationStatus.MATERIALIZED
    assert dataset_result.normalization_status is NormalizationPipelineStatus.LIMITED
    assert dataset_result.degradation_reason is ResultDegradationReason.NORMALIZATION_LIMITED
    assert dataset_result.limitations
    assert result.materialized_count == 1
    assert result.failed_count == 0
    assert audit["result_status"] == "success"
    assert health is not None
    assert health.health_status is DatasetHealthStatus.DEGRADED
    assert store.snapshot_exists(SOURCE, SOURCE_LOCATOR) is True


@pytest.mark.asyncio
async def test_failed_preview_refresh_preserves_previous_valid_snapshot(
    tmp_path: Path,
) -> None:
    """A failed preview generation B must leave generation A queryable."""

    repository = _repository(tmp_path)
    store = SnapshotStore(tmp_path / "snapshots")
    generation_a_path = _seed_generation_a(store)
    connector = _Connector(_failed_normalization_payload())
    tool = DatasetPreviewTool(
        repository,
        SourceConnectorResolver({SOURCE: connector}),
        snapshot_store=store,
    )

    preview_result = await tool.preview_dataset(DATASET_ID, reference_time=REFERENCE_TIME)

    active_payload = store.read_snapshot(SOURCE, SOURCE_LOCATOR)
    query_result = DatasetQueryTool(repository, store).query_dataset(DATASET_ID)
    observed = {
        "preview_status": preview_result.status.value,
        "preview_failure_stage": (
            preview_result.failure_stage.value
            if preview_result.failure_stage is not None
            else None
        ),
        "active_body": active_payload.content.get("body"),
        "active_modified_at": datetime.fromtimestamp(
            generation_a_path.stat().st_mtime,
            tz=UTC,
        ),
        "query_status": query_result.status.value,
        "query_records": tuple(record.fields for record in query_result.matched_records),
    }
    assert observed == {
        "preview_status": PreviewStatus.FAILED.value,
        "preview_failure_stage": PreviewFailureStage.NORMALIZATION.value,
        "active_body": GENERATION_A_BODY,
        "active_modified_at": GENERATION_A_TIME,
        "query_status": DatasetQueryStatus.SUCCESS.value,
        "query_records": (GENERATION_A_CANONICAL_FIELDS,),
    }


@pytest.mark.asyncio
async def test_failed_preview_without_previous_snapshot_leaves_query_snapshot_missing(
    tmp_path: Path,
) -> None:
    """A failed first preview must not create a fresh poisoned local artifact."""

    repository = _repository(tmp_path)
    store = SnapshotStore(tmp_path / "snapshots")
    connector = _Connector(_failed_normalization_payload())
    tool = DatasetPreviewTool(
        repository,
        SourceConnectorResolver({SOURCE: connector}),
        snapshot_store=store,
    )

    preview_result = await tool.preview_dataset(DATASET_ID, reference_time=REFERENCE_TIME)

    query_result = DatasetQueryTool(repository, store).query_dataset(DATASET_ID)
    observed = {
        "preview_status": preview_result.status.value,
        "preview_failure_stage": (
            preview_result.failure_stage.value
            if preview_result.failure_stage is not None
            else None
        ),
        "snapshot_exists": store.snapshot_exists(SOURCE, SOURCE_LOCATOR),
        "query_status": query_result.status.value,
        "query_freshness": (
            query_result.freshness_status.value
            if query_result.freshness_status is not None
            else None
        ),
        "query_snapshot_id": query_result.snapshot_id,
    }
    assert observed == {
        "preview_status": PreviewStatus.FAILED.value,
        "preview_failure_stage": PreviewFailureStage.NORMALIZATION.value,
        "snapshot_exists": False,
        "query_status": DatasetQueryStatus.SNAPSHOT_MISSING.value,
        "query_freshness": SnapshotFreshnessStatus.MISSING.value,
        "query_snapshot_id": None,
    }
