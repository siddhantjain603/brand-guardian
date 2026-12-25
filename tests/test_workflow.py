import json

from backend.src.graph import nodes, workflow
from tests.conftest import FakeDoc, FakeLLM, FakeStore
from tests.test_nodes import FakeService, URL


def _run():
    return workflow.create_graph().invoke(
        {"video_url": URL, "video_id": "vid_1", "compliance_results": [], "errors": []}
    )


def test_end_to_end_with_fakes(monkeypatch):
    FakeService.fail = None
    FakeService.transcript = {"transcript": "[00:32] We guarantee it", "ocr_text": [], "video_metadata": {}}
    reply = json.dumps({"compliance_results": [
        {"category": "Claims", "severity": "CRITICAL", "description": "d", "timestamp": "00:32"}],
        "final_report": "bad"})
    monkeypatch.setattr(workflow, "index_video_node", nodes.index_video_node)
    monkeypatch.setattr(nodes, "VideoIndexerService", FakeService)
    monkeypatch.setattr(nodes, "get_llm", lambda: FakeLLM([reply]))
    monkeypatch.setattr(nodes, "get_vector_store", lambda: FakeStore([FakeDoc("rule")]))
    state = _run()
    assert state["final_status"] == "FAIL"


def test_indexer_error_skips_the_model(monkeypatch):
    called = []
    monkeypatch.setattr(nodes, "VideoIndexerService", FakeService)
    FakeService.fail = RuntimeError("x")
    monkeypatch.setattr(nodes, "get_llm", lambda: called.append(1))
    monkeypatch.setattr(nodes, "get_vector_store", lambda: called.append(1))
    state = _run()
    FakeService.fail = None
    assert state["final_status"] == "ERROR"
    assert called == []
