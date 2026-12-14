"""Checks that successive loads become a history of changes."""

from decimal import Decimal

import duckdb
import pytest
from dbt_helpers import contract, dbt_build, write_batch


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("history")
    write_batch(tmp / "raw", "b1", [contract("X", valor_del_contrato="100"), contract("Y")])
    changed = {"valor_del_contrato": "150", "estado_contrato": "Modificado"}
    write_batch(tmp / "raw", "b2", [contract("X", **changed)])
    # Same tracked values again: only the paid amount moved, so it is not a new version.
    write_batch(tmp / "raw", "b3", [contract("X", **changed, valor_pagado="10")])
    write_batch(tmp / "raw", "b4", [contract("X", valor_del_contrato="100")])
    result = dbt_build(tmp / "raw", tmp / "secop.duckdb")
    assert result.returncode == 0, result.stdout
    with duckdb.connect(tmp / "secop.duckdb", read_only=True) as connection:
        yield lambda sql: connection.execute(sql).fetchall()


def test_each_change_is_a_version(warehouse):
    rows = warehouse("""
        SELECT version, valor_contrato, estado, es_actual
        FROM silver.historial_contratos WHERE id_contrato = 'X' ORDER BY version
    """)
    assert rows == [
        (1, Decimal("100.00"), "en ejecución", False),
        (2, Decimal("150.00"), "modificado", False),
        (3, Decimal("100.00"), "en ejecución", True),
    ]


def test_versions_do_not_leave_gaps(warehouse):
    assert warehouse("""
        SELECT count(*) FROM silver.historial_contratos a
        JOIN silver.historial_contratos b
          ON b.id_contrato = a.id_contrato AND b.version = a.version + 1
        WHERE a.vigente_hasta != b.vigente_desde
    """) == [(0,)]
    assert warehouse("""
        SELECT count(*) FROM silver.historial_contratos
        WHERE es_actual != (vigente_hasta IS NULL)
    """) == [(0,)]


def test_changes_show_before_and_after(warehouse):
    rows = warehouse("""
        SELECT id_contrato, valor_anterior, valor_nuevo, variacion_valor,
               estado_anterior, estado_nuevo
        FROM gold.cambios_contratos ORDER BY detectado_en
    """)
    assert rows == [
        ("X", Decimal("100.00"), Decimal("150.00"), Decimal("50.00"), "en ejecución", "modificado"),
        (
            "X",
            Decimal("150.00"),
            Decimal("100.00"),
            Decimal("-50.00"),
            "modificado",
            "en ejecución",
        ),
    ]
