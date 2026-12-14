"""Replaces personal document numbers with codes that only the key holder can reproduce."""

import hashlib
import hmac
from collections.abc import Callable

MIN_KEY_LENGTH = 32


def make_pseudonymizer(key: str | None) -> Callable[[str], str]:
    """Return a keyed hash. A plain hash would be reversible by trying every ID number."""
    if not key or len(key) < MIN_KEY_LENGTH:
        raise ValueError(f"SECOP_HMAC_KEY debe tener al menos {MIN_KEY_LENGTH} caracteres")
    secret = key.encode()

    def pseudonymize(document: str) -> str:
        return hmac.new(secret, document.encode(), hashlib.sha256).hexdigest()[:32]

    return pseudonymize
