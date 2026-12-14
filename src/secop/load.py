"""Loads one partition safely: complete, from a single version of the source, or not at all."""

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from secop.client import SocrataClient, SourceError
from secop.extract import Partition, count_rows, iter_pages
from secop.raw import BatchWriter, Manifest
from secop.schema import check_schema

log = logging.getLogger(__name__)

ATTEMPTS_PER_PARTITION = 2

PageFilter = Callable[[list[dict[str, Any]]], list[dict[str, Any]]]


def load_partition(
    client: SocrataClient,
    root: Path,
    batch_id: str,
    partition: Partition,
    page_size: int = 10_000,
    select: PageFilter | None = None,
) -> Manifest:
    """Download a partition and publish it only if it is complete and consistent.

    `select` may drop rows before they are stored; completeness is checked on what was read.
    """
    for _ in range(ATTEMPTS_PER_PARTITION):
        started = time.monotonic()
        before = client.metadata()
        if new_columns := check_schema(before.columns):
            log.warning("columnas nuevas en la fuente: %s", ", ".join(new_columns))

        writer = BatchWriter(root, batch_id, partition.key, before.rows_updated_at)
        read = 0
        for page in iter_pages(client, partition, page_size):
            read += len(page)
            if rows := select(page) if select else page:
                writer.write_page(rows)
            log.info("%s: %d filas descargadas", partition.key, read)
        expected = count_rows(client, partition)

        # Checked before the count: a refreshed source explains a mismatch by itself.
        if client.metadata().rows_updated_at != before.rows_updated_at:
            log.warning("%s: la fuente cambió durante la descarga, se repite", partition.key)
            writer.discard()
            continue
        if read != expected:
            writer.discard()
            raise SourceError(
                f"{partition.key}: la fuente informa {expected} filas y se leyeron {read}"
            )
        manifest = writer.publish()
        seconds = time.monotonic() - started
        log.info(
            "%s: publicado, %d filas guardadas en %.0f s", partition.key, manifest.rows, seconds
        )
        return manifest
    raise SourceError(f"{partition.key}: la fuente cambió en cada intento de descarga")
