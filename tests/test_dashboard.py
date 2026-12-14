"""Runs the real dashboard on a small fictional warehouse."""

from pathlib import Path

import duckdb
import pytest
from dbt_helpers import contract, dbt_build, write_batch
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).parent.parent / "dashboard" / "app.py")
HEALTH = {"codigo_entidad": "700000002", "nombre_entidad": "HOSPITAL FICTICIO", "sector": "Salud"}
PUBLIC = {"modalidad_de_contratacion": "Licitación pública"}

ROWS = [
    contract("A", valor_del_contrato="3000000"),
    contract("B", **HEALTH, **PUBLIC, valor_del_contrato="1000000"),
    contract("C", **HEALTH, valor_del_contrato="0"),
    contract("D", documento_proveedor="No Definido", valor_del_contrato="1000000"),
]


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("dashboard")
    write_batch(tmp / "raw", "b1", ROWS)
    result = dbt_build(tmp / "raw", tmp / "secop.duckdb")
    assert result.returncode == 0, result.stdout
    return tmp


@pytest.fixture
def app(folder, monkeypatch):
    monkeypatch.setenv("SECOP_DB", str(folder / "secop.duckdb"))
    return AppTest.from_file(APP, default_timeout=60)


def metrics(app):
    return {m.label: m.value for m in app.metric}


def test_shows_totals(app):
    app.run()
    assert not app.exception
    assert metrics(app) == {
        "Contratos firmados": "4",
        "Valor contratado": "$5,0 millones",
        "Contratación directa, en número": "75,0%",
        "Contratación directa, en valor": "80,0%",
    }


def test_sector_filter_changes_totals(app):
    app.run()
    app.selectbox(key="sector").select("Salud").run()
    assert not app.exception
    assert metrics(app)["Contratos firmados"] == "2"
    assert metrics(app)["Contratación directa, en valor"] == "0,0%"


def test_says_how_much_has_no_known_provider(app):
    app.run()
    assert any("20,0% del valor" in c.value for c in app.caption)


def test_explains_when_there_is_nothing_to_show(app):
    app.run()
    messages = [i.value for i in app.info]
    assert any("Ninguna entidad" in m for m in messages)  # all below the default minimum
    assert any("Todavía no hay cambios" in m for m in messages)


def test_lists_entities_above_the_minimum(app):
    app.run()
    app.selectbox(key="minimo").select(1).run()
    assert not app.exception
    assert "HOSPITAL FICTICIO" in set(app.dataframe[0].value["Entidad"])


def test_does_not_keep_the_database_open(app, folder):
    app.run()
    duckdb.connect(folder / "secop.duckdb").close()  # a writer can get in


def test_shows_changes(app, folder):
    changed = contract("A", valor_del_contrato="5000000")
    write_batch(folder / "raw", "b2", [changed])
    result = dbt_build(folder / "raw", folder / "secop.duckdb")
    assert result.returncode == 0, result.stdout
    app.run()
    assert not app.exception
    assert not any("Todavía no hay cambios" in i.value for i in app.info)
    assert metrics(app)["Valor contratado"] == "$7,0 millones"


def test_missing_database_tells_what_to_run(app, monkeypatch, tmp_path):
    monkeypatch.setenv("SECOP_DB", str(tmp_path / "no-existe.duckdb"))
    app.run()
    assert not app.exception
    assert "dbt build" in app.error[0].value
