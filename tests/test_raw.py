import duckdb
import pytest

from secop.raw import BatchWriter, Manifest, read_manifest, row_hash
from secop.schema import COLUMNS


def make_writer(root, batch_id="b1"):
    return BatchWriter(root, batch_id, "2026-12", source_updated_at=100)


def read_all(root):
    """Return the published rows as dicts, read the way later stages will read them."""
    result = duckdb.sql(f"SELECT * FROM read_parquet('{root}/contratos/*/*.parquet')")
    return [dict(zip(result.columns, row, strict=True)) for row in result.fetchall()]


def test_omitted_fields_become_null_text_columns(tmp_path):
    writer = make_writer(tmp_path)
    writer.write_page([{"id_contrato": "A"}])
    writer.publish()
    [row] = read_all(tmp_path)
    assert row["id_contrato"] == "A"
    assert row["valor_del_contrato"] is None
    types = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{tmp_path}/contratos/*/*.parquet')")
    described = {name: kind for name, kind, *_ in types.fetchall()}
    assert {described[c] for c in (*COLUMNS, "_batch_id", "_ingested_at", "_row_hash")} == {
        "VARCHAR"
    }


def test_values_are_kept_verbatim(tmp_path):
    writer = make_writer(tmp_path)
    source = {
        "id_contrato": "A",
        "duraci_n_del_contrato": "11 Mes(es)",
        "ciudad": "No definido",
        "valor_del_contrato": "0100.50",
        "objeto_del_contrato": " línea 1\nlínea 2 ",
    }
    writer.write_page([source])
    writer.publish()
    [row] = read_all(tmp_path)
    assert {key: row[key] for key in source} == source


def test_non_text_values_are_stored_as_json(tmp_path):
    writer = make_writer(tmp_path)
    writer.write_page([{"id_contrato": "A", "es_pyme": True, "ciudad": {"x": "ñ"}}])
    writer.publish()
    [row] = read_all(tmp_path)
    assert (row["es_pyme"], row["ciudad"]) == ("true", '{"x": "ñ"}')


def test_rows_carry_batch_metadata(tmp_path):
    writer = make_writer(tmp_path)
    writer.write_page([{"id_contrato": "A"}])
    writer.publish()
    [row] = read_all(tmp_path)
    assert row["_batch_id"] == "b1"
    assert row["_row_hash"] == row_hash({"id_contrato": "A"})
    assert row["_ingested_at"].endswith("+00:00")


def test_hash_ignores_key_order_but_detects_changes():
    a = {"id_contrato": "A", "ciudad": "X"}
    assert row_hash(a) == row_hash({"ciudad": "X", "id_contrato": "A"})
    assert row_hash({"id_contrato": "A"}) != row_hash(a)


def test_unpublished_batch_is_invisible(tmp_path):
    make_writer(tmp_path).write_page([{"id_contrato": "A"}])
    assert read_manifest(tmp_path, "b1") is None
    assert not list(tmp_path.glob("contratos/**/*.parquet"))


def test_new_writer_clears_leftovers_from_crash(tmp_path):
    crashed = make_writer(tmp_path)
    crashed.write_page([{"id_contrato": "A"}])
    crashed.write_page([{"id_contrato": "B"}])
    writer = make_writer(tmp_path)
    writer.write_page([{"id_contrato": "C"}])
    assert writer.publish().rows == 1
    assert [r["id_contrato"] for r in read_all(tmp_path)] == ["C"]


def test_discard_removes_pages_and_allows_restart(tmp_path):
    writer = make_writer(tmp_path)
    writer.write_page([{"id_contrato": "A"}])
    writer.discard()
    assert not list(tmp_path.rglob("*.parquet"))


def test_empty_batch_is_readable(tmp_path):
    manifest = make_writer(tmp_path).publish()
    assert manifest.rows == 0
    assert read_all(tmp_path) == []
    other = make_writer(tmp_path, "b2")
    other.write_page([{"id_contrato": "A"}])
    other.publish()
    assert len(read_all(tmp_path)) == 1


def test_manifest_round_trip(tmp_path):
    writer = make_writer(tmp_path)
    writer.write_page([{"id_contrato": "A"}, {"id_contrato": "B"}])
    manifest = writer.publish()
    assert isinstance(manifest, Manifest)
    assert (manifest.batch_id, manifest.partition, manifest.rows, manifest.source_updated_at) == (
        "b1",
        "2026-12",
        2,
        100,
    )
    assert read_manifest(tmp_path, "b1") == manifest


def test_publish_never_overwrites(tmp_path):
    first = make_writer(tmp_path)
    first.write_page([{"id_contrato": "A"}])
    first.publish()
    second = make_writer(tmp_path)
    second.write_page([{"id_contrato": "B"}])
    with pytest.raises(FileExistsError):
        second.publish()
    assert [r["id_contrato"] for r in read_all(tmp_path)] == ["A"]
