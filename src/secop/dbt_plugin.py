"""dbt-duckdb plugin that makes seudonimo(text) available in SQL models."""

import os
from typing import Any

from dbt.adapters.duckdb.plugins import BasePlugin

from secop.pseudonym import make_pseudonymizer


class Plugin(BasePlugin):
    def initialize(self, plugin_config: dict[str, Any]) -> None:
        # Read here, not in profiles.yml, so the key never reaches dbt logs or artifacts.
        self._pseudonymize = make_pseudonymizer(os.environ.get("SECOP_HMAC_KEY"))

    def configure_connection(self, conn: Any) -> None:
        conn.create_function("seudonimo", self._pseudonymize, ["VARCHAR"], "VARCHAR")
