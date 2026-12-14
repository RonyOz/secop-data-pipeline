"""Brings what is new or changed since the last load and stores only those contracts."""

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb

from secop.client import SocrataClient, SourceError
from secop.extract import SCOPE_START, UNSIGNED, Partition, count_rows
from secop.load import load_partition
from secop.raw import Manifest, list_manifests, row_hash

log = logging.getLogger(__name__)

DAILY = "diario"
# The source publishes contracts several days late: on 2026-12-13 it had almost no
# signatures after 2026-12-03. Re-reading a margin is cheap because repeats are dropped.
MARGIN = timedelta(days=10)
IN_SCOPE = f"fecha_de_firma >= '{SCOPE_START}T00:00:00.000'"


@dataclass(frozen=True)
class DailyResult:
    since: date | None = None
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    local_total: int = 0
    source_total: int = 0
    already_loaded: bool = False


def run_daily(client: SocrataClient, root: Path) -> DailyResult:
    runs = _group_by_run(list_manifests(root))
    _require_complete_backfill(runs)
    finished = [run for run in runs.values() if _is_finished(run)]

    version = client.metadata().rows_updated_at
    if any(all(m.source_updated_at == version for m in run) for run in finished):
        return DailyResult(already_loaded=True)

    known = KnownContracts(root)
    since = known.latest_date() - MARGIN
    log.info("buscando contratos firmados o modificados desde %s", since)
    start = f"'{since}T00:00:00.000'"
    partition = Partition(
        DAILY,
        # Unsigned contracts have no reliable date, so they are always compared.
        f"fecha_de_firma IS NULL OR ({IN_SCOPE} AND "
        f"(fecha_de_firma >= {start} OR ultima_actualizacion >= {start}))",
    )
    load_partition(client, root, f"{DAILY}-{version}__{DAILY}", partition, select=known.only_news)

    scope = Partition("total", f"fecha_de_firma IS NULL OR {IN_SCOPE}")
    return DailyResult(
        since=since,
        new=len(known.new),
        changed=len(known.changed),
        unchanged=len(known.unchanged),
        local_total=known.total + len(known.new),
        source_total=count_rows(client, scope),
    )


class KnownContracts:
    """The latest stored version of every contract, to tell news from repeats."""

    def __init__(self, root: Path) -> None:
        # Sets, not counters: a page is seen twice if the source changes mid-download.
        self.new: set[str] = set()
        self.changed: set[str] = set()
        self.unchanged: set[str] = set()
        self._db = duckdb.connect()
        self._db.execute(
            """
            CREATE TABLE known AS
            SELECT id_contrato, _row_hash AS hash, fecha_de_firma, ultima_actualizacion
            FROM read_parquet(?, hive_partitioning = false)
            QUALIFY row_number() OVER (PARTITION BY id_contrato ORDER BY _ingested_at DESC) = 1
            """,
            [f"{root}/contratos/*/*.parquet"],
        )
        [[self.total]] = self._db.execute("SELECT count(*) FROM known").fetchall()

    def latest_date(self) -> date:
        """Last day the stored data reaches, ignoring dates that have not happened yet."""
        now = datetime.now(UTC).isoformat()
        [[signed, updated]] = self._db.execute(
            """
            SELECT max(fecha_de_firma) FILTER (fecha_de_firma <= $now),
                   max(ultima_actualizacion) FILTER (ultima_actualizacion <= $now)
            FROM known
            """,
            {"now": now},
        ).fetchall()
        dates = [value for value in (signed, updated) if value]
        if not dates:
            raise SourceError("los datos locales no tienen fechas; repite el backfill")
        return date.fromisoformat(min(dates)[:10])

    def only_news(self, page: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ids = [row["id_contrato"] for row in page]
        stored = dict(
            self._db.execute(
                "SELECT id_contrato, hash FROM known WHERE id_contrato IN (SELECT unnest(?))", [ids]
            ).fetchall()
        )
        news = []
        for row in page:
            id_contrato = row["id_contrato"]
            if id_contrato not in stored:
                self.new.add(id_contrato)
            elif stored[id_contrato] != row_hash(row):
                self.changed.add(id_contrato)
            else:
                self.unchanged.add(id_contrato)
                continue
            news.append(row)
        return news


def _group_by_run(manifests: list[Manifest]) -> dict[str, list[Manifest]]:
    runs = defaultdict(list)
    for manifest in manifests:
        runs[manifest.batch_id.split("__")[0]].append(manifest)
    return runs


def _is_finished(run: list[Manifest]) -> bool:
    # The unsigned partition is the last one a backfill publishes; a daily load has only one.
    return any(m.partition in (UNSIGNED, DAILY) for m in run)


def _require_complete_backfill(runs: dict[str, list[Manifest]]) -> None:
    if any(_is_finished(run) for run in runs.values()):
        return
    pending = ", ".join(runs) or "hist-2026"
    raise SourceError(f"falta terminar la carga inicial: secop backfill --run-id {pending}")
