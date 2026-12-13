import httpx
import pytest

from secop.client import SocrataClient, SourceError, SourceMetadata


class FakeServer:
    """Replays canned responses (or raises canned errors) and records requests."""

    def __init__(self, *responses):
        self._responses = list(responses)
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def make_client(*responses, **kwargs):
    server = FakeServer(*responses)
    delays = []
    client = SocrataClient(transport=httpx.MockTransport(server), sleep=delays.append, **kwargs)
    return client, server, delays


def test_retries_503_then_succeeds():
    client, _, delays = make_client(
        httpx.Response(503), httpx.Response(503), httpx.Response(200, json=[{"n": "1"}])
    )
    assert client.query({"$limit": "1"}) == [{"n": "1"}]
    assert len(delays) == 2


def test_respects_retry_after():
    client, _, delays = make_client(
        httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=[])
    )
    client.query({})
    assert delays[0] >= 7


def test_ignores_non_numeric_retry_after():
    client, _, delays = make_client(
        httpx.Response(429, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}),
        httpx.Response(200, json=[]),
    )
    assert client.query({}) == []
    assert len(delays) == 1


def test_retries_network_error():
    client, _, delays = make_client(httpx.ReadTimeout("slow"), httpx.Response(200, json=[]))
    assert client.query({}) == []
    assert len(delays) == 1


def test_retries_truncated_json():
    client, _, delays = make_client(
        httpx.Response(200, text='[{"n":'), httpx.Response(200, json=[])
    )
    assert client.query({}) == []
    assert len(delays) == 1


def test_does_not_retry_400():
    client, _, delays = make_client(httpx.Response(400, json={"message": "No such column: x"}))
    with pytest.raises(SourceError, match="No such column"):
        client.query({})
    assert delays == []


def test_gives_up_after_max_retries():
    client, _, delays = make_client(*[httpx.Response(503) for _ in range(3)], max_retries=2)
    with pytest.raises(SourceError, match="503"):
        client.query({})
    assert len(delays) == 2


def test_sends_query_to_dataset_with_token():
    client, server, _ = make_client(httpx.Response(200, json=[]), token="abc")
    client.query({"$select": "count(*) as n"})
    request = server.requests[0]
    assert request.url.host == "www.datos.gov.co"
    assert request.url.path == "/resource/jbjy-vk9h.json"
    assert request.url.params["$select"] == "count(*) as n"
    assert request.headers["X-App-Token"] == "abc"


def test_omits_token_header_when_not_configured():
    client, server, _ = make_client(httpx.Response(200, json=[]))
    client.query({})
    assert "X-App-Token" not in server.requests[0].headers


def test_metadata_reads_columns_and_timestamp():
    client, server, _ = make_client(
        httpx.Response(
            200, json={"columns": [{"fieldName": "id_contrato"}], "rowsUpdatedAt": 1765566270}
        )
    )
    assert client.metadata() == SourceMetadata(frozenset({"id_contrato"}), 1765566270)
    assert server.requests[0].url.path == "/api/views/jbjy-vk9h.json"
