"""HTTP access to the SECOP II dataset, hiding transient failures from callers."""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx

BASE_URL = "https://www.datos.gov.co"
DATASET_ID = "jbjy-vk9h"
MAX_BACKOFF_SECONDS = 60


class SourceError(Exception):
    """The source rejected a request or stayed unavailable after every retry."""


@dataclass(frozen=True)
class SourceMetadata:
    columns: frozenset[str]
    rows_updated_at: int


class SocrataClient:
    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        token: str | None = None,
        max_retries: int = 5,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = httpx.Client(
            base_url=BASE_URL,
            transport=transport,
            headers={"X-App-Token": token} if token else {},
            timeout=httpx.Timeout(120, connect=10),
        )
        self._max_retries = max_retries
        self._sleep = sleep

    def query(self, params: dict[str, str]) -> list[dict[str, Any]]:
        """Run a SoQL query and return its rows."""
        return self._get_json(f"/resource/{DATASET_ID}.json", params)

    def metadata(self) -> SourceMetadata:
        """Return the source columns and when its rows were last replaced."""
        body = self._get_json(f"/api/views/{DATASET_ID}.json", {})
        return SourceMetadata(
            columns=frozenset(column["fieldName"] for column in body["columns"]),
            rows_updated_at=body["rowsUpdatedAt"],
        )

    def _get_json(self, path: str, params: dict[str, str]) -> Any:
        attempt = 0
        while True:
            retry_after = 0.0
            try:
                response = self._http.get(path, params=params)
                if response.is_success:
                    return response.json()
                problem = f"HTTP {response.status_code}: {_error_message(response)}"
                if response.status_code != 429 and response.status_code < 500:
                    raise SourceError(problem)
                retry_after = _retry_after_seconds(response)
            except httpx.TransportError as error:
                problem = f"{type(error).__name__}: {error}"
            except ValueError:
                # A 200 with a cut or non-JSON body is a broken transfer, not an answer.
                problem = "response is not valid JSON"

            if attempt == self._max_retries:
                raise SourceError(f"gave up after {attempt + 1} attempts: {problem}")
            # Full jitter: random waits stop many clients from retrying in lockstep.
            backoff = random.uniform(0, min(MAX_BACKOFF_SECONDS, 2**attempt))
            self._sleep(max(retry_after, backoff))
            attempt += 1


def _retry_after_seconds(response: httpx.Response) -> float:
    value = response.headers.get("Retry-After", "")
    return float(value) if value.isdecimal() else 0.0


def _error_message(response: httpx.Response) -> str:
    try:
        return str(response.json()["message"])
    except (ValueError, KeyError, TypeError):
        return response.reason_phrase
