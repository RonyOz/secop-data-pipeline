"""Raw layer: append-only Parquet batches that become visible all at once."""

import hashlib
import json
import shutil
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from secop.schema import COLUMNS

MANIFEST_NAME = "_manifest.json"
METADATA_COLUMNS = ("_batch_id", "_ingested_at", "_row_hash")
RAW_SCHEMA = pa.schema([(name, pa.string()) for name in (*COLUMNS, *METADATA_COLUMNS)])


@dataclass(frozen=True)
class Manifest:
    batch_id: str
    partition: str
    rows: int
    source_updated_at: int
    started_at: str
    finished_at: str


class BatchWriter:
    """Writes pages to a hidden folder; publish() moves the finished batch into place."""

    def __init__(self, root: Path, batch_id: str, partition: str, source_updated_at: int) -> None:
        self.rows = 0
        self._batch_id = batch_id
        self._partition = partition
        self._source_updated_at = source_updated_at
        self._started_at = _now()
        self._parts = 0
        self._tmp = root / "_tmp" / batch_id
        self._final = _batch_path(root, batch_id)
        self.discard()  # A crashed run may have left pages from the same batch.
        self._tmp.mkdir(parents=True)

    def write_page(self, rows: list[dict[str, Any]]) -> None:
        ingested_at = _now()
        records = [
            {
                **{column: _as_text(row.get(column)) for column in COLUMNS},
                "_batch_id": self._batch_id,
                "_ingested_at": ingested_at,
                "_row_hash": row_hash(row),
            }
            for row in rows
        ]
        table = pa.Table.from_pylist(records, schema=RAW_SCHEMA)
        pq.write_table(table, self._tmp / f"part-{self._parts:05d}.parquet", compression="zstd")
        self._parts += 1
        self.rows += len(rows)

    def publish(self) -> Manifest:
        if self._final.exists():
            raise FileExistsError(f"el lote {self._batch_id} ya fue publicado")
        if self._parts == 0:
            self.write_page([])  # Keeps an empty batch readable next to the others.
        manifest = Manifest(
            batch_id=self._batch_id,
            partition=self._partition,
            rows=self.rows,
            source_updated_at=self._source_updated_at,
            started_at=self._started_at,
            finished_at=_now(),
        )
        (self._tmp / MANIFEST_NAME).write_text(json.dumps(asdict(manifest), indent=2))
        self._final.parent.mkdir(parents=True, exist_ok=True)
        # Renaming a folder is atomic: readers see the whole batch or nothing.
        self._tmp.rename(self._final)
        return manifest

    def discard(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)


def read_manifest(root: Path, batch_id: str) -> Manifest | None:
    path = _batch_path(root, batch_id) / MANIFEST_NAME
    return Manifest(**json.loads(path.read_text())) if path.exists() else None


def list_manifests(root: Path) -> list[Manifest]:
    paths = sorted((root / "contratos").glob(f"batch=*/{MANIFEST_NAME}"))
    return [Manifest(**json.loads(path.read_text())) for path in paths]


def row_hash(row: dict[str, Any]) -> str:
    """Fingerprint of the requested columns, used to detect changed contracts."""
    canonical = json.dumps([_as_text(row.get(c)) for c in sorted(COLUMNS)], ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _as_text(value: Any) -> str | None:
    if value is None or isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _batch_path(root: Path, batch_id: str) -> Path:
    return root / "contratos" / f"batch={batch_id}"


def _now() -> str:
    return datetime.now(UTC).isoformat()
