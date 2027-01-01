from fastapi.testclient import TestClient

from abdul.agent import Agent
from abdul.llm.mock import MockLLM


def test_health_and_chat(tmp_settings, memory, monkeypatch):
    import abdul.server as server

    llm = MockLLM(script=['{"final": "pong"}'])
    server.settings = tmp_settings
    server.agent = Agent(settings=tmp_settings, llm=llm, memory=memory)
    client = TestClient(server.app)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["provider"] == "mock"
    chat = client.post("/chat", json={"message": "ping", "session_id": "web"})
    assert chat.status_code == 200
    assert chat.json()["reply"] == "pong"
    history = client.get("/sessions/web")
    assert history.json()["messages"]
    index = client.get("/")
    assert index.status_code == 200
    assert "Abdul" in index.text
    assert "holographic" in index.text.lower() or "Gideon" in index.text
    assert "MACHELA LABS" in index.text
    assert "S.T.A.R." not in index.text
    assert "STAR LABS" not in index.text.upper()


def test_chat_stream_and_static_assets(tmp_settings, memory):
    import abdul.server as server

    llm = MockLLM(script=['{"final": "stream-pong"}'])
    server.settings = tmp_settings
    server.agent = Agent(settings=tmp_settings, llm=llm, memory=memory)
    client = TestClient(server.app)
    with client.stream("POST", "/chat/stream", json={"message": "ping", "session_id": "stream"}) as response:
        assert response.status_code == 200
        body = "".join(response.iter_text())
    assert "event: done" in body
    assert "stream-pong" in body
    assert "event: token" in body
    history = client.get("/sessions/stream")
    assert history.json()["messages"][-1]["content"] == "stream-pong"
    three = client.get("/static/vendor/three.module.js")
    assert three.status_code == 200
    assert "Three.js" in three.text or "REVISION" in three.text
    core = client.get("/static/core.js")
    assert core.status_code == 200
    css = client.get("/static/styles.css")
    assert css.status_code == 200


def test_evolution_log_endpoint(tmp_settings, memory, tmp_path, monkeypatch):
    import json

    import abdul.server as server
    from abdul.evolution.log import write_log

    log_dir = tmp_path / "evo-logs"
    write_log(log_dir, {"status": "dry_run_ok", "summary": "Document the mock provider"})
    monkeypatch.setattr(type(tmp_settings), "evolution_log_dir", property(lambda self: log_dir))
    server.settings = tmp_settings
    server.agent = Agent(settings=tmp_settings, llm=MockLLM(), memory=memory)
    client = TestClient(server.app)
    payload = client.get("/evolution?limit=5")
    assert payload.status_code == 200
    logs = payload.json()["logs"]
    assert logs
    assert logs[0]["status"] == "dry_run_ok"
    assert "mock provider" in json.dumps(logs[0])
