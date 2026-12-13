"""Loads the whole scope once, one partition at a time, and can resume after a failure."""

import logging
import time
from datetime import date
from pathlib import Path

from secop.client import SocrataClient, SourceError
from secop.extract import Partition, build_partitions, count_rows, iter_pages
from secop.raw import BatchWriter, Manifest, read_manifest
from secop.schema import check_schema

log = logging.getLogger(__name__)

ATTEMPTS_PER_PARTITION = 2


def run_backfill(
    client: SocrataClient,
    root: Path,
    run_id: str,
    start: date,
    today: date,
    page_size: int = 10_000,
) -> list[Manifest]:
    """Load every partition, skipping those this run_id already published."""
    manifests = []
    for partition in build_partitions(start, today):
        batch_id = f"{run_id}__{partition.key}"
        manifest = read_manifest(root, batch_id)
        if manifest:
            log.info("%s: ya estaba publicado, se omite", partition.key)
        else:
            manifest = _load_partition(client, root, batch_id, partition, page_size)
        manifests.append(manifest)
    return manifests


def _load_partition(
    client: SocrataClient, root: Path, batch_id: str, partition: Partition, page_size: int
) -> Manifest:
    for _ in range(ATTEMPTS_PER_PARTITION):
        started = time.monotonic()
        before = client.metadata()
        if new_columns := check_schema(before.columns):
            log.warning("columnas nuevas en la fuente: %s", ", ".join(new_columns))

        writer = BatchWriter(root, batch_id, partition.key, before.rows_updated_at)
        for page in iter_pages(client, partition, page_size):
            writer.write_page(page)
            log.info("%s: %d filas descargadas", partition.key, writer.rows)
        expected = count_rows(client, partition)

        # Checked before the count: a refreshed source explains a mismatch by itself.
        if client.metadata().rows_updated_at != before.rows_updated_at:
            log.warning("%s: la fuente cambió durante la descarga, se repite", partition.key)
            writer.discard()
            continue
        if writer.rows != expected:
            writer.discard()
            raise SourceError(
                f"{partition.key}: la fuente informa {expected} filas y se leyeron {writer.rows}"
            )
        manifest = writer.publish()
        seconds = time.monotonic() - started
        log.info("%s: publicado, %d filas en %.0f s", partition.key, manifest.rows, seconds)
        return manifest
    raise SourceError(f"{partition.key}: la fuente cambió en cada intento de descarga")
