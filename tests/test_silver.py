"""Runs the real dbt project against a small fictional raw layer."""

from datetime import date, datetime
from decimal import Decimal

import duckdb
import pytest
from dbt_helpers import contract, dbt_build, write_batch

ROWS = [
    contract("OK"),
    contract("CEDULA-CON-PUNTOS", documento_proveedor="1.000.000.001."),
    contract(
        "EMPRESA",
        tipodocproveedor="NIT",
        documento_proveedor="900000001-9",
        proveedor_adjudicado="EMPRESA FICTICIA SAS",
    ),
    contract("SIN-DOCUMENTO", documento_proveedor="No Definido", tipodocproveedor="No Definido"),
    contract(
        "DOCUMENTO-CEROS",
        tipodocproveedor="NIT",
        documento_proveedor="000000000",
        proveedor_adjudicado="EMPRESA SIN NIT",
    ),
    contract("SERVICIOS-CAROS", valor_del_contrato="44000000000"),
    contract("OBRA-PERSONA", valor_del_contrato="44000000000", tipo_de_contrato="Obra"),
    contract("SIN-INICIO", fecha_de_inicio_del_contrato=None),
    contract("POR-INICIAR", fecha_de_inicio_del_contrato=None, estado_contrato="Aprobado"),
    contract("SIN-DURACION", duraci_n_del_contrato="No definido"),
    contract("VALOR-CERO", valor_del_contrato="0"),
    contract("SIN-FIRMA", fecha_de_firma=None, estado_contrato="En ejecución"),
    contract("BORRADOR", fecha_de_firma=None, estado_contrato="Borrador"),
    contract("PAGADO-DE-MAS", valor_pagado="220000000"),
    contract("VALOR-ALTO", valor_del_contrato="1000000000000", tipo_de_contrato="Obra"),
    contract("FIN-ANTES", fecha_de_fin_del_contrato="2026-01-01T00:00:00.000"),
    contract("ANIO-202", fecha_de_fin_del_contrato="0202-12-18T11:59:00.000"),
    contract("ANIO-3030", fecha_de_fin_del_contrato="3030-07-31T11:59:00.000"),
    contract("FECHA-ROTA", fecha_de_inicio_del_contrato="ayer"),
    contract("VALOR-ROTO", valor_del_contrato="mucho"),
    contract("VALOR-NEGATIVO", valor_del_contrato="-5"),
    contract("VALOR-ABSURDO", valor_del_contrato="39251534400000000"),
    contract("REPETIDO", estado_contrato="Modificado"),
]


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("silver")
    write_batch(tmp / "raw", "b1", [contract("REPETIDO", estado_contrato="Aprobado")])
    write_batch(tmp / "raw", "b2", ROWS)
    result = dbt_build(tmp / "raw", tmp / "secop.duckdb")
    assert result.returncode == 0, result.stdout
    with duckdb.connect(tmp / "secop.duckdb", read_only=True) as connection:
        yield connection


def fetch(warehouse, table, id_contrato, *columns):
    sql = f"SELECT {', '.join(columns)} FROM silver.{table} WHERE id_contrato = ?"
    [row] = warehouse.execute(sql, [id_contrato]).fetchall()
    return row


def test_text_becomes_typed_values(warehouse):
    row = fetch(
        warehouse,
        "contratos_limpios",
        "OK",
        "valor_contrato",
        "fecha_firma",
        "fecha_fin::date",
        "duracion_cantidad",
        "duracion_unidad",
        "estado",
        "es_pyme",
    )
    assert row == (
        Decimal("110000000.00"),
        datetime(2026, 1, 19, 10, 8, 17, 290000),
        date(2026, 11, 30),
        11,
        "mes",
        "en ejecución",
        False,
    )


def test_placeholders_become_null(warehouse):
    assert fetch(warehouse, "contratos_limpios", "OK", "ciudad", "sector") == (None, None)
    columns = ("duracion_cantidad", "duracion_unidad")
    assert fetch(warehouse, "contratos_limpios", "SIN-DURACION", *columns) == (None, None)


def test_people_are_pseudonymized(warehouse):
    provider, name, company = fetch(
        warehouse, "contratos_limpios", "OK", "proveedor_id", "proveedor_nombre", "es_empresa"
    )
    assert provider.startswith("P-") and "1000000001" not in provider
    assert (name, company) == (None, False)


def test_same_person_matches_despite_document_format(warehouse):
    plain = fetch(warehouse, "contratos_limpios", "OK", "proveedor_id")
    dotted = fetch(warehouse, "contratos_limpios", "CEDULA-CON-PUNTOS", "proveedor_id")
    assert plain == dotted


def test_companies_stay_identified_without_check_digit(warehouse):
    columns = ("proveedor_id", "proveedor_nombre", "es_empresa")
    row = fetch(warehouse, "contratos_limpios", "EMPRESA", *columns)
    assert row == ("NIT-900000001", "EMPRESA FICTICIA SAS", True)


def test_no_personal_data_in_any_table(warehouse):
    tables = warehouse.execute(
        "SELECT table_schema || '.' || table_name FROM information_schema.tables"
    ).fetchall()
    assert tables
    for [table] in tables:
        content = str(warehouse.execute(f"SELECT * FROM {table}").fetchall())
        for personal in ("1000000001", "1.000.000.001", "Persona Ficticia", "710000001"):
            assert personal not in content, table


@pytest.mark.parametrize(
    ("id_contrato", "rule"),
    [
        ("FIN-ANTES", "fin_antes_de_inicio"),
        ("ANIO-202", "fecha_fuera_de_rango"),
        ("ANIO-3030", "fecha_fuera_de_rango"),
        ("FECHA-ROTA", "fecha_no_convertible"),
        ("VALOR-ROTO", "valor_no_convertible"),
        ("VALOR-NEGATIVO", "valor_negativo"),
        ("VALOR-ABSURDO", "valor_fuera_de_rango"),
    ],
)
def test_errors_go_to_quarantine_with_reason(warehouse, id_contrato, rule):
    [errors] = fetch(warehouse, "contratos_cuarentena", id_contrato, "errores")
    assert rule in errors


@pytest.mark.parametrize(
    ("id_contrato", "warnings"),
    [
        ("OK", []),
        ("BORRADOR", []),
        ("VALOR-CERO", ["valor_cero"]),
        ("SIN-FIRMA", ["sin_firma"]),
        ("PAGADO-DE-MAS", ["pagado_mayor_que_valor"]),
        ("VALOR-ALTO", ["valor_muy_alto"]),
        ("SIN-DOCUMENTO", ["proveedor_sin_documento"]),
        ("DOCUMENTO-CEROS", ["proveedor_sin_documento"]),
        ("SIN-INICIO", ["sin_fecha_inicio"]),
        ("SERVICIOS-CAROS", ["servicios_de_persona_muy_altos"]),
        ("OBRA-PERSONA", []),
        ("POR-INICIAR", []),
    ],
)
def test_warnings_stay_in_clean_table(warehouse, id_contrato, warnings):
    assert fetch(warehouse, "contratos_limpios", id_contrato, "advertencias") == (warnings,)


def test_latest_version_wins_and_totals_reconcile(warehouse):
    assert fetch(warehouse, "contratos_limpios", "REPETIDO", "estado") == ("modificado",)
    count = "SELECT count(*) FROM silver."
    [[clean]] = warehouse.execute(count + "contratos_limpios").fetchall()
    [[quarantined]] = warehouse.execute(count + "contratos_cuarentena").fetchall()
    assert (clean, quarantined) == (16, 7)


def test_build_fails_without_key(tmp_path):
    write_batch(tmp_path / "raw", "b1", [contract("OK")])
    result = dbt_build(tmp_path / "raw", tmp_path / "secop.duckdb", key=None)
    assert result.returncode != 0
    assert "SECOP_HMAC_KEY" in result.stdout + result.stderr
