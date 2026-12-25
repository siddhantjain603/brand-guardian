import threading

import pytest
from fastapi.testclient import TestClient

from backend.src.api import server

URL = "https://youtu.be/dT7S75eYhcQ"


class FakeGraph:
    def __init__(self, result=None, error=None, gate=None):
        self.result, self.error, self.gate, self.inputs = result, error, gate, None

    def invoke(self, inputs):
        self.inputs = inputs
        if self.gate:
            self.gate.wait(5)
        if self.error:
            raise self.error
        return {**inputs, **(self.result or {})}


@pytest.fixture
def client(monkeypatch):
    server._active_audits = 0
    return TestClient(server.app)


def use(monkeypatch, graph):
    monkeypatch.setattr(server, "compliance_graph", graph)
    return graph


def test_audit_ok_returns_fields(client, monkeypatch):
    g = use(monkeypatch, FakeGraph({
        "final_status": "FAIL", "final_report": "bad",
        "compliance_results": [{"category": "c", "severity": "CRITICAL", "description": "d",
                                "timestamp": "00:32", "source": "a.pdf p.1"}]}))
    r = client.post("/audit", json={"video_url": URL})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "FAIL" and body["errors"] == []
    assert body["compliance_results"][0]["timestamp"] == "00:32"
    assert g.inputs["video_url"] == "https://www.youtube.com/watch?v=dT7S75eYhcQ"


def test_error_status_is_200_with_errors(client, monkeypatch):
    use(monkeypatch, FakeGraph({"final_status": "ERROR", "final_report": "x", "errors": ["too long"]}))
    body = client.post("/audit", json={"video_url": URL}).json()
    assert body["status"] == "ERROR" and body["errors"] == ["too long"]


@pytest.mark.parametrize("url", ["http://169.254.169.254/", "https://evil.com/x", "", "abc"])
def test_bad_url_is_422_and_graph_not_called(client, monkeypatch, url):
    g = use(monkeypatch, FakeGraph())
    assert client.post("/audit", json={"video_url": url}).status_code == 422
    assert g.inputs is None


def test_crash_is_generic_500(client, monkeypatch):
    use(monkeypatch, FakeGraph(error=RuntimeError("key=SECRET")))
    r = client.post("/audit", json={"video_url": URL})
    assert r.status_code == 500 and "SECRET" not in r.text
    assert server._active_audits == 0  # slot released


def test_api_key(client, monkeypatch):
    use(monkeypatch, FakeGraph({"final_status": "PASS"}))
    monkeypatch.setenv("API_KEY", "s3cret")
    assert client.post("/audit", json={"video_url": URL}).status_code == 401
    assert client.post("/audit", json={"video_url": URL}, headers={"X-API-Key": "no"}).status_code == 401
    assert client.post("/audit", json={"video_url": URL}, headers={"X-API-Key": "s3cret"}).status_code == 200
    assert client.get("/health").status_code == 200  # health stays open


def test_concurrency_limit_returns_429(client, monkeypatch):
    monkeypatch.setenv("MAX_CONCURRENT_AUDITS", "1")
    gate = threading.Event()
    use(monkeypatch, FakeGraph({"final_status": "PASS"}, gate=gate))
    first = {}
    t = threading.Thread(target=lambda: first.update(r=client.post("/audit", json={"video_url": URL})))
    t.start()
    for _ in range(100):
        if server._active_audits == 1:
            break
        threading.Event().wait(0.02)
    assert client.post("/audit", json={"video_url": URL}).status_code == 429
    gate.set()
    t.join()
    assert first["r"].status_code == 200
    assert server._active_audits == 0


def test_health_lists_names_only(client, monkeypatch):
    monkeypatch.setenv("AZURE_SEARCH_API_KEY", "top-secret-value")
    body = client.get("/health").json()
    assert body["ready"] is False
    assert "AZURE_SEARCH_ENDPOINT" in body["missing_settings"]
    assert "top-secret-value" not in str(body)
    assert "AZURE_SEARCH_API_KEY" not in body["missing_settings"]


def test_frontend_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "Brand Guardian" in r.text
