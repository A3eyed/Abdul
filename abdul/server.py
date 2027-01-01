"""Local HTTP API and web UI."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from abdul.agent import Agent
from abdul.config import load_settings
from abdul.evolution.log import read_history
from abdul.evolution.loop import run_evolution

WEB_DIR = Path(__file__).resolve().parent / "web"

settings = load_settings()
agent = Agent(settings=settings)

app = FastAPI(title="Abdul", description="Local-first personal AI assistant", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"


class RememberRequest(BaseModel):
    value: str
    key: str | None = None


class EvolveRequest(BaseModel):
    dry_run: bool = True


@app.get("/")
def index():
    index_path = WEB_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"name": "Abdul", "docs": "/docs"}


@app.get("/health")
def health():
    llm_health = agent.llm.health()
    return {
        "status": "ok" if llm_health.get("ok") else "degraded",
        "service": "Abdul",
        "provider": agent.llm.provider,
        "model": agent.llm.model,
        "llm": llm_health,
        "paid_plugins": {
            "openai": settings.paid_openai.enabled,
            "grok": settings.paid_grok.enabled,
            "anthropic": settings.paid_anthropic.enabled,
        },
    }


@app.post("/chat")
def chat(req: ChatRequest):
    result = agent.chat(req.message, session_id=req.session_id)
    return {
        "reply": result.reply,
        "session_id": result.session_id,
        "model": result.model,
        "provider": result.provider,
        "tools": result.tool_trace,
    }


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    def generate():
        try:
            for event in agent.chat_events(req.message, session_id=req.session_id):
                name = str(event.get("event") or "message")
                yield f"event: {name}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:
            payload = {"event": "error", "message": str(exc)}
            yield f"event: error\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/sessions")
def sessions():
    return {"sessions": agent.memory.list_sessions()}


@app.get("/sessions/{session_id}")
def session_messages(session_id: str):
    return {"session_id": session_id, "messages": agent.memory.get_messages(session_id, limit=200)}


@app.get("/memory")
def memory(query: str = ""):
    return {"facts": agent.memory.recall(query, limit=50)}


@app.post("/memory")
def remember(req: RememberRequest):
    return agent.memory.remember(req.value, key=req.key, source="api")


@app.get("/tick")
def tick():
    return agent.tick()


@app.get("/evolution")
def evolution_logs(limit: int = 20):
    capped = max(1, min(int(limit or 20), 100))
    return {"logs": read_history(settings.evolution_log_dir, limit=capped)}


@app.post("/evolve")
def evolve(req: EvolveRequest = EvolveRequest()):
    return run_evolution(dry_run=req.dry_run, settings=settings)


def run() -> None:
    import uvicorn

    uvicorn.run("abdul.server:app", host=settings.host, port=settings.port, reload=False)
