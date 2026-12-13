"""Data profiling: aggregate questions about the source, answered by its own server."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from secop.client import DATASET_ID, SocrataClient

SIGNED_IN_SCOPE = "fecha_de_firma >= '2026-01-01T00:00:00.000'"


@dataclass(frozen=True)
class ProfileCheck:
    name: str
    question: str
    params: dict[str, str]


def _count_where(name: str, question: str, where: str) -> ProfileCheck:
    return ProfileCheck(name, question, {"$select": "count(*) as n", "$where": where})


def _top_values(name: str, question: str, column: str) -> ProfileCheck:
    return ProfileCheck(
        name,
        question,
        {
            "$select": f"{column}, count(*) as n",
            "$where": SIGNED_IN_SCOPE,
            "$group": column,
            "$order": "n desc",
            "$limit": "20",
        },
    )


CHECKS: tuple[ProfileCheck, ...] = (
    ProfileCheck("total", "¿Cuántos contratos hay en total?", {"$select": "count(*) as n"}),
    ProfileCheck(
        "por_mes",
        "¿Cuántos contratos de 2026 hay por mes de firma, y cuántos tienen fecha de actualización?",
        {
            "$select": "date_trunc_ym(fecha_de_firma) as mes, count(*) as n, "
            "count(ultima_actualizacion) as con_actualizacion",
            "$where": SIGNED_IN_SCOPE,
            "$group": "mes",
            "$order": "mes",
        },
    ),
    ProfileCheck(
        "por_estado",
        "¿En qué estado están los contratos de 2026, y cuántos tienen fecha de actualización?",
        {
            "$select": "estado_contrato, count(*) as n, "
            "count(ultima_actualizacion) as con_actualizacion",
            "$where": SIGNED_IN_SCOPE,
            "$group": "estado_contrato",
            "$order": "n desc",
        },
    ),
    ProfileCheck(
        "sin_firma_por_estado",
        "¿En qué estado están los contratos sin fecha de firma?",
        {
            "$select": "estado_contrato, count(*) as n",
            "$where": "fecha_de_firma IS NULL",
            "$group": "estado_contrato",
            "$order": "n desc",
        },
    ),
    _count_where(
        "valor_cero",
        "¿Cuántos contratos de 2026 tienen valor cero?",
        f"{SIGNED_IN_SCOPE} AND valor_del_contrato = 0",
    ),
    _count_where(
        "valor_negativo",
        "¿Cuántos contratos de 2026 tienen valor negativo?",
        f"{SIGNED_IN_SCOPE} AND valor_del_contrato < 0",
    ),
    _count_where(
        "fin_antes_de_inicio",
        "¿Cuántos contratos de 2026 terminan antes de empezar?",
        f"{SIGNED_IN_SCOPE} AND fecha_de_fin_del_contrato < fecha_de_inicio_del_contrato",
    ),
    _count_where(
        "firma_futura",
        "¿Cuántos contratos tienen fecha de firma posterior a 2026?",
        "fecha_de_firma >= '2027-01-01T00:00:00.000'",
    ),
    _top_values(
        "tipo_proveedor",
        "¿Con qué documento se identifican los proveedores en 2026?",
        "tipodocproveedor",
    ),
    _top_values("modalidad", "¿Cómo se contrató en 2026?", "modalidad_de_contratacion"),
    _top_values(
        "duracion",
        "¿Cómo viene escrita la duración en 2026? (20 valores más frecuentes)",
        "duraci_n_del_contrato",
    ),
)


def run_profile(client: SocrataClient) -> dict[str, list[dict[str, Any]]]:
    return {check.name: client.query(check.params) for check in CHECKS}


def render_markdown(results: dict[str, list[dict[str, Any]]], measured_at: datetime) -> str:
    """Render results as a report, showing the query behind each answer."""
    lines = [
        "# Perfil de la fuente: SECOP II - Contratos Electrónicos",
        "",
        f"Dataset `{DATASET_ID}` · Medido el {measured_at:%Y-%m-%d %H:%M} UTC",
        "",
        "Generado con `secop perfil`. Solo contiene conteos, sin datos de personas.",
    ]
    for check in CHECKS:
        if check.name in results:
            lines += ["", f"## {check.question}", "", *_table(results[check.name]), ""]
            lines += ["```text", *(f"{k}={v}" for k, v in check.params.items()), "```"]
    return "\n".join(lines) + "\n"


def _table(rows: list[dict[str, Any]]) -> list[str]:
    if not rows:
        return ["Sin resultados."]
    # Null fields are missing from a row, so columns come from all rows, not the first.
    columns = list(dict.fromkeys(column for row in rows for column in row))
    return [
        "| " + " | ".join(columns) + " |",
        "|" + "---|" * len(columns),
        *("| " + " | ".join(_cell(row.get(c)) for c in columns) + " |" for row in rows),
    ]


def _cell(value: Any) -> str:
    return "(nulo)" if value is None else str(value).replace("|", r"\|")
