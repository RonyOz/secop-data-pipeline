"""Command line entry point."""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from secop.client import SocrataClient, SourceError
from secop.profile import render_markdown, run_profile


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="secop")
    commands = parser.add_subparsers(dest="command", required=True)
    perfil = commands.add_parser("perfil", help="mide cómo vienen los datos en la fuente")
    perfil.add_argument("--salida", type=Path, required=True, help="archivo Markdown a escribir")
    args = parser.parse_args(argv)

    client = SocrataClient(token=os.environ.get("SOCRATA_APP_TOKEN"))
    try:
        report = render_markdown(run_profile(client), datetime.now(UTC))
    except SourceError as error:
        print(f"Error de la fuente: {error}", file=sys.stderr)
        return 1
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(report, encoding="utf-8")
    print(f"Reporte escrito en {args.salida}")
    return 0
