"""Command line entry point."""

import argparse
import logging
import os
import re
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from secop.backfill import run_backfill
from secop.client import SocrataClient, SourceError
from secop.daily import run_daily
from secop.extract import SCOPE_START
from secop.profile import render_markdown, run_profile

DBT_DIR = Path("dbt")


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # It logs every URL at INFO.

    client = SocrataClient(token=os.environ.get("SOCRATA_APP_TOKEN"))
    try:
        if args.command == "perfil":
            _perfil(client, args.salida)
        elif args.command == "backfill":
            _backfill(client, args)
        else:
            return _diario(client, args)
    except SourceError as error:
        print(f"Error de la fuente: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrumpido. Repite el mismo comando para continuar.", file=sys.stderr)
        if args.command == "backfill":
            print(f"Los bloques publicados de '{args.run_id}' se omitirán.", file=sys.stderr)
        return 130
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="secop")
    commands = parser.add_subparsers(dest="command", required=True)

    perfil = commands.add_parser("perfil", help="mide cómo vienen los datos en la fuente")
    perfil.add_argument("--salida", type=Path, required=True, help="archivo Markdown a escribir")

    backfill = commands.add_parser("backfill", help="descarga los contratos a la capa cruda")
    backfill.add_argument("--run-id", type=_run_id, required=True, help="nombre de la carga")
    backfill.add_argument(
        "--desde",
        type=date.fromisoformat,
        default=SCOPE_START,
        help="primer mes de firma, AAAA-MM-DD (por defecto 2026-01-01)",
    )
    backfill.add_argument("--datos", type=Path, default=Path("data/raw"), help="carpeta de salida")

    diario = commands.add_parser("diario", help="trae lo nuevo y lo modificado")
    diario.add_argument("--datos", type=Path, default=Path("data/raw"), help="capa cruda")
    diario.add_argument(
        "--solo-descarga", action="store_true", help="no reconstruir las tablas con dbt"
    )
    return parser.parse_args(argv)


def _run_id(value: str) -> str:
    # It becomes part of a folder name.
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise argparse.ArgumentTypeError("usa solo letras, números, guiones y guiones bajos")
    return value


def _perfil(client: SocrataClient, output: Path) -> None:
    report = render_markdown(run_profile(client), datetime.now(UTC))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"Reporte escrito en {output}")


def _backfill(client: SocrataClient, args: argparse.Namespace) -> None:
    today = datetime.now(UTC).date()
    manifests = run_backfill(client, args.datos, args.run_id, args.desde, today)
    total = sum(manifest.rows for manifest in manifests)
    print(f"Carga '{args.run_id}' completa: {total} filas en {len(manifests)} bloques")


def _diario(client: SocrataClient, args: argparse.Namespace) -> int:
    result = run_daily(client, args.datos)
    if result.already_loaded:
        print("SECOP no ha publicado una versión nueva desde la última carga.")
    else:
        print(
            f"Desde {result.since}: {result.new} nuevos, {result.changed} modificados, "
            f"{result.unchanged} sin cambios"
        )
        if result.local_total != result.source_total:
            print(
                f"Aviso: hay {result.local_total} contratos locales y {result.source_total} en "
                "SECOP. Si la diferencia persiste, haz un backfill con otro --run-id."
            )
    if args.solo_descarga:
        return 0
    # Runs even without new data: a previous build may have failed after its download.
    if _run_dbt(args.datos) != 0:
        print("Los datos se descargaron, pero dbt falló. Revisa su salida.", file=sys.stderr)
        return 1
    return 0


def _run_dbt(root: Path) -> int:
    if not (DBT_DIR / "dbt_project.yml").exists():
        print("No encuentro dbt/. Ejecuta desde la raíz del proyecto.", file=sys.stderr)
        return 1
    dbt = Path(sys.executable).parent / "dbt"
    env = {**os.environ, "SECOP_RAW_DIR": str(root.resolve())}
    # Paths in profiles.yml are relative to the dbt folder.
    return subprocess.run([dbt, "build", "--quiet"], cwd=DBT_DIR, env=env).returncode
