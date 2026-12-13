from datetime import UTC, datetime

import httpx

from secop.client import SocrataClient
from secop.profile import CHECKS, render_markdown, run_profile

PERSONAL = {
    "documento_proveedor",
    "proveedor_adjudicado",
    "codigo_proveedor",
    "objeto_del_contrato",
}


def test_checks_only_request_aggregates():
    for check in CHECKS:
        assert "count(" in check.params["$select"]
        assert not any(col in " ".join(check.params.values()) for col in PERSONAL)


def test_check_names_are_unique():
    assert len({check.name for check in CHECKS}) == len(CHECKS)


def test_profile_runs_every_check():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=[{"n": "3"}]))
    results = run_profile(SocrataClient(transport=transport))
    assert results == {check.name: [{"n": "3"}] for check in CHECKS}


def test_report_shows_question_and_values():
    md = render_markdown({"total": [{"n": "5755554"}]}, datetime(2026, 12, 13, tzinfo=UTC))
    question = next(check.question for check in CHECKS if check.name == "total")
    assert "2026-12-13" in md
    assert question in md
    assert "5755554" in md


def test_report_shows_null_group_omitted_by_the_api():
    # Socrata drops null fields, so the null group arrives without its key.
    md = render_markdown(
        {"tipo_proveedor": [{"tipodocproveedor": "NIT", "n": "2"}, {"n": "1"}]},
        datetime(2026, 12, 13, tzinfo=UTC),
    )
    assert "| NIT | 2 |" in md
    assert "| (nulo) | 1 |" in md


def test_report_escapes_table_separators():
    md = render_markdown(
        {"tipo_proveedor": [{"tipodocproveedor": "a|b", "n": "1"}]},
        datetime(2026, 12, 13, tzinfo=UTC),
    )
    assert r"| a\|b | 1 |" in md
