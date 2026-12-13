"""Command line entry point."""

import argparse
import logging
import os
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from secop.backfill import run_backfill
from secop.client import SocrataClient, SourceError
from secop.profile import render_markdown, run_profile


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # It logs every URL at INFO.

    client = SocrataClient(token=os.environ.get("SOCRATA_APP_TOKEN"))
    try:
        if args.command == "perfil":
            _perfil(client, args.salida)
        else:
            _backfill(client, args)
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
        default=date(2026, 1, 1),
        help="primer mes de firma, AAAA-MM-DD (por defecto 2026-01-01)",
    )
    backfill.add_argument("--datos", type=Path, default=Path("data/raw"), help="carpeta de salida")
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
