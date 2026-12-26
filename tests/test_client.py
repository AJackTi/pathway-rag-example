import json
import httpx
import pytest

from pathway_rag.client import PathwayAPIError, PathwayClient
from pathway_rag.config import Settings


def _make_client(handler, api_key: str | None = "secret-pathway-token-555"):
    settings = Settings(base_url="http://127.0.0.1:8000", api_key=api_key)
    http_client = httpx.Client(base_url=settings.base_url, transport=httpx.MockTransport(handler))
    return PathwayClient(settings, http_client=http_client)


def test_statistics_inputs_retrieve_answer_and_list_documents():
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/v1/statistics":
            return httpx.Response(200, json={"file_count": 4, "last_modified": 1735200000, "last_indexed": 1735200001})
        if path == "/v1/inputs":
            return httpx.Response(
                200,
                json=[{"path": "data/live_docs/pricing_alerts.md", "modified_at": 1735200000, "seen_at": 1735200001}],
            )
        if path == "/v1/retrieve":
            body = json.loads(request.content.decode())
            assert body["query"] == "ALERT-FIN-01"
            assert body["k"] == 3
            assert body["filepath_globpattern"] == "*pricing*"
            return httpx.Response(
                200,
                json=[
                    {
                        "text": "ALERT-FIN-01 triggers at $5,000/day.",
                        "metadata": {"path": "data/live_docs/pricing_alerts.md"},
                        "dist": 0.11,
                    }
                ],
            )
        if path == "/v2/answer":
            body = json.loads(request.content.decode())
            assert body["prompt"] == "What is ALERT-FIN-01?"
            assert body["return_context_docs"] is True
            return httpx.Response(
                200,
                json={
                    "response": "ALERT-FIN-01 triggers at $5,000/day.",
                    "context_docs": [
                        {"text": "ALERT-FIN-01 triggers at $5,000/day.", "metadata": {"path": "pricing_alerts.md"}}
                    ],
                },
            )
        if path == "/v2/list_documents":
            return httpx.Response(200, json=[{"path": "data/live_docs/pricing_alerts.md", "status": "indexed"}])
        return httpx.Response(404)

    with _make_client(handler) as client:
        stats = client.statistics()
        assert stats.file_count == 4 and stats.last_indexed == 1735200001

        inputs = client.inputs()
        assert len(inputs) == 1 and "pricing_alerts.md" in inputs[0]["path"]

        chunks = client.retrieve("ALERT-FIN-01", k=3, filepath_globpattern="*pricing*")
        assert len(chunks) == 1 and chunks[0].dist == pytest.approx(0.11)

        ans = client.answer("What is ALERT-FIN-01?", return_context_docs=True)
        assert "$5,000/day" in ans.response and len(ans.context_docs) == 1

        docs = client.list_documents()
        assert len(docs) == 1


def test_errors_redact_token_and_wrap_non_json_and_validate():
    secret = "secret-pathway-token-555"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/statistics":
            return httpx.Response(401, json={"detail": f"Bad Bearer {secret}"})
        if request.url.path == "/v1/inputs":
            return httpx.Response(200, text="<html>Not JSON</html>")
        return httpx.Response(500)

    with _make_client(handler, api_key=secret) as client:
        with pytest.raises(PathwayAPIError) as exc_info:
            client.statistics()
        assert secret not in str(exc_info.value)

        with pytest.raises(PathwayAPIError, match="JSON"):
            client.inputs()

        with pytest.raises(ValueError, match="Query"):
            client.retrieve("   ")
        with pytest.raises(ValueError, match="k"):
            client.retrieve("test", k=0)
