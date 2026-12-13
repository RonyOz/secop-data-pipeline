import pytest

from secop.client import SourceError
from secop.schema import COLUMNS, KNOWN_SOURCE_COLUMNS, check_schema


def test_accepts_known_schema():
    assert check_schema(KNOWN_SOURCE_COLUMNS) == []


def test_missing_requested_column_fails():
    with pytest.raises(SourceError, match="valor_del_contrato"):
        check_schema(KNOWN_SOURCE_COLUMNS - {"valor_del_contrato"})


def test_new_source_column_is_reported():
    assert check_schema(KNOWN_SOURCE_COLUMNS | {"nueva"}) == ["nueva"]


def test_forbidden_columns_are_never_requested():
    forbidden = (
        "banco",
        "cuenta",
        "domicilio",
        "g_nero",
        "representante",
        "supervisor",
        "ordenador",
    )
    assert not [c for c in COLUMNS if any(f in c for f in forbidden)]
