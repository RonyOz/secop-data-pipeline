"""Checks the star schema and the business tables on a small fictional raw layer."""

from datetime import date
from decimal import Decimal

import duckdb
import pytest
from dbt_helpers import contract, dbt_build, write_batch

COMPANY = {"tipodocproveedor": "NIT", "documento_proveedor": "900000001"}
OTHER = {
    "tipodocproveedor": "NIT",
    "documento_proveedor": "900000002",
    "proveedor_adjudicado": "OTRA FICTICIA SAS",
}
PUBLIC = {"modalidad_de_contratacion": "Licitación pública"}
TOWN = {"codigo_entidad": "700000002", "nombre_entidad": "HOSPITAL FICTICIO"}

ROWS = [
    # Entity 1: 80 to one company, 20 to another. The entity and the company change names.
    contract(
        "A",
        **COMPANY,
        proveedor_adjudicado="NOMBRE VIEJO SAS",
        nombre_entidad="NOMBRE VIEJO",
        valor_del_contrato="30",
        fecha_de_firma="2026-01-10T00:00:00.000",
    ),
    contract(
        "B",
        **COMPANY,
        proveedor_adjudicado="NOMBRE NUEVO SAS",
        valor_del_contrato="50",
        fecha_de_firma="2026-03-10T00:00:00.000",
    ),
    contract("C", **OTHER, **PUBLIC, valor_del_contrato="20"),
    # Not signed: kept as a fact, left out of spending.
    contract(
        "D", **OTHER, valor_del_contrato="999", fecha_de_firma=None, estado_contrato="Borrador"
    ),
    # Quarantined: must not reach gold facts, but counts against the entity's data quality.
    contract("E", **OTHER, valor_del_contrato="39251534400000000"),
    # Entity 2: unknown provider.
    contract("F", **TOWN, documento_proveedor="No Definido", valor_del_contrato="10"),
    contract(
        "H",
        codigo_entidad="700000003",
        tipodocproveedor="Otro",
        documento_proveedor="X-55",
        fecha_de_firma=None,
        estado_contrato="Borrador",
    ),
    contract("G", **TOWN, valor_del_contrato="40", modalidad_de_contratacion="Mínima cuantía"),
]


@pytest.fixture(scope="module")
def gold(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("gold")
    write_batch(tmp / "raw", "b1", ROWS)
    result = dbt_build(tmp / "raw", tmp / "secop.duckdb")
    assert result.returncode == 0, result.stdout
    with duckdb.connect(tmp / "secop.duckdb", read_only=True) as connection:
        yield lambda sql: connection.execute(sql).fetchall()


def test_fact_has_one_row_per_clean_contract(gold):
    assert gold("SELECT id_contrato FROM gold.fct_contratos ORDER BY 1") == [
        (i,) for i in "ABCDFGH"
    ]


def test_joining_every_dimension_keeps_totals(gold):
    joined = gold("""
        SELECT count(*), sum(valor_contrato)
        FROM gold.fct_contratos
        JOIN gold.dim_entidad USING (entidad_id)
        JOIN gold.dim_proveedor USING (proveedor_id)
        WHERE esta_firmado
    """)
    assert joined == [(5, Decimal("150.00"))]


def test_dimensions_keep_the_most_recent_name(gold):
    assert gold("SELECT nombre FROM gold.dim_entidad WHERE entidad_id = '700000001'") == [
        ("ALCALDÍA FICTICIA",)
    ]
    assert gold("SELECT nombre FROM gold.dim_proveedor WHERE proveedor_id = 'NIT-900000001'") == [
        ("NOMBRE NUEVO SAS",)
    ]


def test_unknown_provider_has_its_own_row(gold):
    assert gold("SELECT proveedor_id FROM gold.fct_contratos WHERE id_contrato = 'F'") == [
        ("DESCONOCIDO",)
    ]
    assert gold("SELECT tipo FROM gold.dim_proveedor WHERE proveedor_id = 'DESCONOCIDO'") == [
        ("desconocido",)
    ]


def test_fact_measures_and_flags(gold):
    assert gold("""
        SELECT fecha_firma, duracion_dias, es_contratacion_directa, esta_firmado
        FROM gold.fct_contratos WHERE id_contrato IN ('C', 'D') ORDER BY id_contrato
    """) == [(date(2026, 1, 19), 314, False, True), (None, 314, True, False)]


def test_calendar_describes_dates(gold):
    assert gold("SELECT anio, mes, mes_nombre FROM gold.dim_fecha WHERE fecha = '2026-03-10'") == [
        (2026, 3, "marzo")
    ]


def test_concentration_uses_signed_contracts_with_known_provider(gold):
    rows = gold("""
        SELECT entidad_id, proveedores, valor_total, valor_proveedor_principal,
               participacion_principal
        FROM gold.concentracion_proveedores ORDER BY entidad_id
    """)
    assert rows == [
        ("700000001", 2, Decimal("100.00"), Decimal("80.00"), 0.8),
        ("700000002", 1, Decimal("40.00"), Decimal("40.00"), 1.0),
    ]


def test_direct_contracting_by_number_and_value(gold):
    rows = gold("""
        SELECT entidad_id, contratos, contratos_directos, valor_total, valor_directo
        FROM gold.contratacion_directa ORDER BY entidad_id
    """)
    assert rows == [
        ("700000001", 3, 2, Decimal("100.00"), Decimal("80.00")),
        ("700000002", 2, 1, Decimal("50.00"), Decimal("10.00")),
    ]


def test_quality_by_entity_counts_quarantined_contracts(gold):
    rows = gold("""
        SELECT entidad_id, contratos, con_errores, con_advertencias
        FROM gold.calidad_por_entidad ORDER BY entidad_id
    """)
    assert rows == [("700000001", 5, 1, 0), ("700000002", 2, 0, 1), ("700000003", 1, 0, 0)]


def test_unclear_document_type_is_not_called_a_person(gold):
    rows = gold("""
        SELECT id_contrato, tipo, nombre
        FROM gold.fct_contratos JOIN gold.dim_proveedor USING (proveedor_id)
        WHERE id_contrato IN ('G', 'H') ORDER BY 1
    """)
    assert rows == [("G", "persona", None), ("H", "sin clasificar", None)]
