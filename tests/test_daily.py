import re
from datetime import date

import duckdb
import httpx
import pytest

from secop.client import SocrataClient, SourceError
from secop.daily import run_daily
from secop.raw import BatchWriter
from secop.schema import KNOWN_SOURCE_COLUMNS

SIGNED = {"fecha_de_firma": "2026-12-07T15:00:00.000"}


class FakeSource:
    def __init__(self, rows, updated_at=200, total=None):
        self.rows = rows
        self.updated_at = updated_at
        self.total = total
        self.filters = []

    def __call__(self, request):
        if request.url.path.startswith("/api/views"):
            columns = [{"fieldName": c} for c in KNOWN_SOURCE_COLUMNS]
            return httpx.Response(200, json={"columns": columns, "rowsUpdatedAt": self.updated_at})
        params = request.url.params
        is_delta = "ultima_actualizacion" in params["$where"]
        if "count(" in params["$select"]:
            n = len(self.rows) if is_delta or self.total is None else self.total
            return httpx.Response(200, json=[{"n": str(n)}])
        self.filters.append(params["$where"])
        return httpx.Response(200, json=self.rows)


def publish(root, batch_id, partition, rows, updated_at=100):
    writer = BatchWriter(root, batch_id, partition, updated_at)
    writer.write_page(rows)
    writer.publish()


@pytest.fixture
def root(tmp_path):
    publish(
        tmp_path,
        "hist__2026-12",
        "2026-12",
        [
            {"id_contrato": "A", "valor_del_contrato": "100", **SIGNED},
            {"id_contrato": "B", "valor_del_contrato": "5", **SIGNED},
        ],
    )
    publish(tmp_path, "hist__sin-firma", "sin-firma", [])
    return tmp_path


def run(source, root):
    client = SocrataClient(transport=httpx.MockTransport(source), sleep=lambda seconds: None)
    return run_daily(client, root)


def stored(root):
    sql = f"""SELECT id_contrato, valor_del_contrato
              FROM read_parquet('{root}/contratos/*/*.parquet') ORDER BY ALL"""
    return duckdb.sql(sql).fetchall()


def test_stores_only_new_and_changed_contracts(root):
    source = FakeSource(
        [
            {"id_contrato": "A", "valor_del_contrato": "150", **SIGNED},
            {"id_contrato": "B", "valor_del_contrato": "5", **SIGNED},
            {"id_contrato": "C", "valor_del_contrato": "7", **SIGNED},
        ]
    )
    result = run(source, root)
    assert (result.new, result.changed, result.unchanged) == (1, 1, 1)
    assert stored(root) == [("A", "100"), ("A", "150"), ("B", "5"), ("C", "7")]


def test_asks_for_signed_or_updated_since_latest_data_minus_margin(root):
    source = FakeSource([])
    assert run(source, root).since == date(2026, 11, 27)
    [where] = source.filters
    assert "fecha_de_firma >= '2026-11-27T00:00:00.000'" in where
    assert "ultima_actualizacion >= '2026-11-27T00:00:00.000'" in where
    assert "fecha_de_firma IS NULL" in where
    # Old contracts updated now stay out: the project covers contracts signed since 2026.
    assert "fecha_de_firma >= '2026-01-01T00:00:00.000'" in where


def test_future_dates_do_not_move_the_start(root):
    # A typo such as year 2099 must not make the next loads skip everything.
    typo = {"id_contrato": "Z", "fecha_de_firma": "2099-01-01T00:00:00.000"}
    publish(root, "hist2__sin-firma", "sin-firma", [typo])
    assert run(FakeSource([]), root).since == date(2026, 11, 27)


def test_same_source_version_is_not_downloaded_again(root):
    source = FakeSource([{"id_contrato": "C", **SIGNED}])
    assert run(source, root).new == 1
    again = run(source, root)
    assert again.already_loaded
    assert len(source.filters) == 1


def test_value_that_goes_back_is_stored_as_a_change(root):
    run(FakeSource([{"id_contrato": "A", "valor_del_contrato": "150", **SIGNED}], 200), root)
    back = FakeSource([{"id_contrato": "A", "valor_del_contrato": "100", **SIGNED}], 300)
    assert run(back, root).changed == 1


def test_reports_contracts_that_do_not_match_the_source_total(root):
    result = run(FakeSource([{"id_contrato": "C", **SIGNED}], total=10), root)
    assert (result.local_total, result.source_total) == (3, 10)


def test_needs_a_finished_backfill(tmp_path):
    with pytest.raises(SourceError, match="backfill"):
        run(FakeSource([]), tmp_path)
    publish(tmp_path, "hist__2026-12", "2026-12", [{"id_contrato": "A", **SIGNED}])
    with pytest.raises(SourceError, match=re.escape("hist")):
        run(FakeSource([]), tmp_path)


def test_unfinished_backfill_does_not_count_as_loaded(root):
    publish(root, "nuevo__2026-01", "2026-01", [], updated_at=200)
    assert not run(FakeSource([], updated_at=200), root).already_loaded
