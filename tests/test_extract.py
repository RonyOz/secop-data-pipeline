from datetime import date

import httpx
import pytest

from secop.client import SocrataClient, SourceError
from secop.extract import Partition, build_partitions, count_rows, iter_pages
from secop.schema import COLUMNS

PARTITION = Partition("2026-12", "fecha_de_firma >= '2026-12-01T00:00:00.000'")


def make_client(*pages, repeat=False):
    requests = []
    remaining = list(pages)

    def handler(request):
        requests.append(request)
        page = remaining[0] if repeat else remaining.pop(0)
        return httpx.Response(200, json=page)

    return SocrataClient(transport=httpx.MockTransport(handler)), requests


def rows(*ids):
    return [{"id_contrato": i} for i in ids]


def test_partitions_cover_months_and_unsigned():
    parts = build_partitions(date(2026, 11, 1), date(2026, 12, 13))
    assert [p.key for p in parts] == ["2026-11", "2026-12", "sin-firma"]
    assert parts[0].where == (
        "fecha_de_firma >= '2026-11-01T00:00:00.000' AND fecha_de_firma < '2026-12-01T00:00:00.000'"
    )
    assert parts[2].where == "fecha_de_firma IS NULL"


def test_partitions_cross_year_end():
    parts = build_partitions(date(2026, 12, 1), date(2027, 1, 5))
    assert [p.key for p in parts] == ["2026-12", "2027-01", "sin-firma"]
    assert "< '2027-01-01T00:00:00.000'" in parts[0].where


def test_last_month_has_no_upper_bound():
    parts = build_partitions(date(2026, 12, 1), date(2026, 12, 13))
    assert parts[0].where == "fecha_de_firma >= '2026-12-01T00:00:00.000'"


def test_pages_continue_after_last_id():
    client, requests = make_client(rows("A", "B"), rows("C"))
    pages = list(iter_pages(client, PARTITION, 2))
    assert [[r["id_contrato"] for r in p] for p in pages] == [["A", "B"], ["C"]]
    first, second = (r.url.params for r in requests)
    assert first["$order"] == "id_contrato"
    assert first["$limit"] == "2"
    assert first["$select"] == ",".join(COLUMNS)
    assert first["$where"] == f"({PARTITION.where})"
    assert second["$where"] == f"({PARTITION.where}) AND id_contrato > 'B'"


def test_full_last_page_ends_with_empty_one():
    client, _ = make_client(rows("A", "B"), [])
    assert list(iter_pages(client, PARTITION, 2)) == [rows("A", "B")]


def test_quotes_in_ids_are_escaped():
    client, requests = make_client(rows("A", "B'1"), [])
    list(iter_pages(client, PARTITION, 2))
    assert "id_contrato > 'B''1'" in requests[1].url.params["$where"]


def test_non_advancing_page_fails():
    client, _ = make_client(rows("A", "B"), repeat=True)
    with pytest.raises(SourceError, match="no avanza"):
        list(iter_pages(client, PARTITION, 2))


def test_count_rows_uses_partition_filter():
    client, requests = make_client([{"n": "7"}])
    assert count_rows(client, PARTITION) == 7
    assert requests[0].url.params["$where"] == PARTITION.where
