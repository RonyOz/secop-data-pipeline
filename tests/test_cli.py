import httpx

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
