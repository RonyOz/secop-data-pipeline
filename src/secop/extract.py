"""Splits the scope into partitions and reads each one page by page."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from secop.client import SocrataClient, SourceError
from secop.schema import COLUMNS

SCOPE_START = date(2026, 1, 1)
UNSIGNED = "sin-firma"


@dataclass(frozen=True)
class Partition:
    key: str
    where: str


def build_partitions(start: date, today: date) -> list[Partition]:
    """One partition per signing month, plus one for unsigned contracts."""
    partitions = []
    month = start.replace(day=1)
    while month <= today:
        following = _next_month(month)
        where = f"fecha_de_firma >= '{month}T00:00:00.000'"
        # The last month stays open so contracts dated in the future are not lost.
        if following <= today:
            where += f" AND fecha_de_firma < '{following}T00:00:00.000'"
        partitions.append(Partition(f"{month:%Y-%m}", where))
        month = following
    return [*partitions, Partition(UNSIGNED, "fecha_de_firma IS NULL")]


def iter_pages(
    client: SocrataClient, partition: Partition, page_size: int = 10_000
) -> Iterator[list[dict[str, Any]]]:
    """Yield pages ordered by id, each one starting after the last id already read."""
    last_id = None
    while True:
        where = f"({partition.where})"
        if last_id is not None:
            escaped = last_id.replace("'", "''")
            where += f" AND id_contrato > '{escaped}'"
        page = client.query(
            {
                "$select": ",".join(COLUMNS),
                "$where": where,
                "$order": "id_contrato",
                "$limit": str(page_size),
            }
        )
        if page:
            if last_id is not None and page[0]["id_contrato"] <= last_id:
                raise SourceError(f"la paginación no avanza en el bloque {partition.key}")
            last_id = page[-1]["id_contrato"]
            yield page
        if len(page) < page_size:
            return


def count_rows(client: SocrataClient, partition: Partition) -> int:
    return int(client.query({"$select": "count(*) as n", "$where": partition.where})[0]["n"])


def _next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)
