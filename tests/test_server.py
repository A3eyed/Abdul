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
