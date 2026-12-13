import json
from datetime import date

import duckdb
import httpx
import pytest

from secop.backfill import run_backfill
from secop.client import SocrataClient, SourceError
from secop.raw import read_manifest
from secop.schema import KNOWN_SOURCE_COLUMNS

NOV, DEC, UNSIGNED = "2026-11-01", ">= '2026-12-01", "IS NULL"


class FakeSource:
    """Small stand-in for the SECOP API: metadata, counts and one page per partition."""

    def __init__(self, data, updated_at=(1,), counts=None, columns=KNOWN_SOURCE_COLUMNS):
        self.data = data
        self.updated_at = list(updated_at)
        self.counts = counts or {}
        self.columns = columns
        self.fail_on = None
        self.page_requests = []

    def __call__(self, request):
        if request.url.path.startswith("/api/views"):
            # Replays each version once, then keeps returning the last one.
            version = self.updated_at.pop(0) if len(self.updated_at) > 1 else self.updated_at[0]
            body = {"columns": [{"fieldName": c} for c in self.columns], "rowsUpdatedAt": version}
            return httpx.Response(200, json=body)
        params = request.url.params
        key = next(k for k in (NOV, DEC, UNSIGNED) if k in params["$where"])
        if "count(" in params["$select"]:
            return httpx.Response(200, json=[{"n": str(self.counts.get(key, len(self.data[key])))}])
        self.page_requests.append(key)
        if key == self.fail_on:
            return httpx.Response(400, json={"message": "boom"})
        return httpx.Response(200, json=[{"id_contrato": i} for i in self.data[key]])


def make_source(**kwargs):
    return FakeSource({NOV: ["A", "B"], DEC: [], UNSIGNED: ["C"]}, **kwargs)


def run(source, root):
    client = SocrataClient(transport=httpx.MockTransport(source), sleep=lambda seconds: None)
    return run_backfill(client, root, "r1", date(2026, 11, 1), date(2026, 12, 13))


def stored_ids(root):
    query = f"SELECT id_contrato FROM read_parquet('{root}/contratos/*/*.parquet') ORDER BY 1"
    return [row[0] for row in duckdb.sql(query).fetchall()]


def test_loads_every_partition(tmp_path):
    manifests = run(make_source(), tmp_path)
    assert [(m.partition, m.rows) for m in manifests] == [
        ("2026-11", 2),
        ("2026-12", 0),
        ("sin-firma", 1),
    ]
    assert stored_ids(tmp_path) == ["A", "B", "C"]


def test_resume_skips_published_partitions(tmp_path):
    source = make_source()
    source.fail_on = DEC
    with pytest.raises(SourceError, match="boom"):
        run(source, tmp_path)
    source.fail_on = None
    source.page_requests.clear()
    assert len(run(source, tmp_path)) == 3
    assert source.page_requests == [DEC, UNSIGNED]
    assert stored_ids(tmp_path) == ["A", "B", "C"]


def test_source_refresh_restarts_partition(tmp_path):
    source = make_source(updated_at=(1, 2))
    manifests = run(source, tmp_path)
    assert manifests[0].source_updated_at == 2
    assert source.page_requests == [NOV, NOV, DEC, UNSIGNED]
    assert stored_ids(tmp_path) == ["A", "B", "C"]


def test_source_that_keeps_changing_fails(tmp_path):
    with pytest.raises(SourceError, match="cambió"):
        run(make_source(updated_at=range(1, 100)), tmp_path)
    assert read_manifest(tmp_path, "r1__2026-11") is None


def test_count_mismatch_is_not_published(tmp_path):
    with pytest.raises(SourceError, match="3.*2"):
        run(make_source(counts={NOV: 3}), tmp_path)
    assert read_manifest(tmp_path, "r1__2026-11") is None
    assert not list(tmp_path.rglob("*.parquet"))


def test_missing_column_stops_before_downloading(tmp_path):
    source = make_source(columns=KNOWN_SOURCE_COLUMNS - {"id_contrato"})
    with pytest.raises(SourceError, match="id_contrato"):
        run(source, tmp_path)
    assert source.page_requests == []


def test_new_column_only_warns(tmp_path, caplog):
    run(make_source(columns=KNOWN_SOURCE_COLUMNS | {"columna_nueva"}), tmp_path)
    assert "columna_nueva" in caplog.text
    assert (
        json.loads((tmp_path / "contratos/batch=r1__2026-11/_manifest.json").read_text())["rows"]
        == 2
    )
