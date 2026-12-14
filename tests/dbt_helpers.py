"""Shared helpers: fictional contracts and a way to run the real dbt project on them."""

import os
import subprocess
import sys
from pathlib import Path

from secop.raw import BatchWriter

DBT_DIR = Path(__file__).parent.parent / "dbt"
KEY = "clave-ficticia-solo-para-pruebas-0123456789"

VALID = {
    "nombre_entidad": "ALCALDÍA FICTICIA",
    "codigo_entidad": "700000001",
    "nit_entidad": "800000001",
    "ciudad": "No Definido",
    "sector": "No aplica/No pertenece",
    "estado_contrato": "En ejecución",
    "tipo_de_contrato": "Prestación de servicios",
    "modalidad_de_contratacion": "Contratación directa",
    "fecha_de_firma": "2026-01-19T10:08:17.290",
    "fecha_de_inicio_del_contrato": "2026-01-20T00:00:00.000",
    "fecha_de_fin_del_contrato": "2026-11-30T23:59:00.000",
    "duraci_n_del_contrato": "11 Mes(es)",
    "dias_adicionados": "0",
    "tipodocproveedor": "Cédula de Ciudadanía",
    "documento_proveedor": "1000000001",
    "proveedor_adjudicado": "Persona Ficticia Uno",
    "codigo_proveedor": "710000001",
    "es_pyme": "No",
    "es_grupo": "No",
    "valor_del_contrato": "110000000",
    "valor_facturado": "0",
    "valor_pagado": "0",
    "valor_pendiente_de_pago": "0",
    "valor_de_pago_adelantado": "0",
}


def contract(id_contrato, **changes):
    row = {**VALID, "id_contrato": id_contrato, **changes}
    return {key: value for key, value in row.items() if value is not None}


def write_batch(root, batch_id, rows):
    writer = BatchWriter(root, batch_id, "2026-01", source_updated_at=1)
    writer.write_page(rows)
    writer.publish()


def dbt_build(raw, database, key=KEY):
    env = {**os.environ, "SECOP_RAW_DIR": str(raw), "SECOP_DB": str(database)}
    env.pop("SECOP_HMAC_KEY", None)
    if key:
        env["SECOP_HMAC_KEY"] = key
    target = database.parent
    command = [Path(sys.executable).parent / "dbt", "build", "--project-dir", DBT_DIR]
    command += ["--profiles-dir", DBT_DIR, "--target-path", target / "target"]
    command += ["--log-path", target / "logs"]
    # dbt loads .env from the working directory, so run away from the real one.
    return subprocess.run(command, env=env, cwd=target, capture_output=True, text=True)
