"""Loads the whole scope once, one partition at a time, and can resume after a failure."""

import logging
from datetime import date
from pathlib import Path

from secop.client import SocrataClient
from secop.extract import build_partitions
from secop.load import load_partition
from secop.raw import Manifest, read_manifest

log = logging.getLogger(__name__)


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
            manifest = load_partition(client, root, batch_id, partition, page_size)
        manifests.append(manifest)
    return manifests
