from datetime import date

import httpx
import pytest

from secop import cli
from secop.client import SocrataClient


def use_response(monkeypatch, response):
    def fake_client(**kwargs):
        transport = httpx.MockTransport(lambda request: response)
        return SocrataClient(transport=transport, sleep=lambda seconds: None)

    monkeypatch.setattr(cli, "SocrataClient", fake_client)


def test_perfil_writes_report(monkeypatch, tmp_path):
    use_response(monkeypatch, httpx.Response(200, json=[{"n": "42"}]))
    output = tmp_path / "nuevo" / "perfil.md"
    assert cli.main(["perfil", "--salida", str(output)]) == 0
    assert "42" in output.read_text(encoding="utf-8")


def test_perfil_reports_source_error_without_traceback(monkeypatch, tmp_path, capsys):
    use_response(monkeypatch, httpx.Response(400, json={"message": "No such column: x"}))
    output = tmp_path / "perfil.md"
    assert cli.main(["perfil", "--salida", str(output)]) == 1
    assert "No such column" in capsys.readouterr().err
    assert not output.exists()


def test_backfill_passes_options(monkeypatch, tmp_path):
    calls = []

    def fake_backfill(client, root, run_id, start, today):
        calls.append((root, run_id, start))
        return []

    monkeypatch.setattr(cli, "run_backfill", fake_backfill)
    args = ["backfill", "--run-id", "r1", "--desde", "2026-12-01", "--datos", str(tmp_path)]
    assert cli.main(args) == 0
    assert calls == [(tmp_path, "r1", date(2026, 12, 1))]


def test_backfill_interrupted_explains_how_to_resume(monkeypatch, tmp_path, capsys):
    def interrupted(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "run_backfill", interrupted)
    assert cli.main(["backfill", "--run-id", "r1", "--datos", str(tmp_path)]) == 130
    assert "r1" in capsys.readouterr().err


def test_backfill_rejects_run_id_that_escapes_the_folder(tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["backfill", "--run-id", "../x", "--datos", str(tmp_path)])
