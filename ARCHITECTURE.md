# Abdul architecture

Abdul is a local agent runtime.

```
CLI / Web UI (Gideon HUD, `/chat` and `/chat/stream`)
    -> Agent loop
        -> Memory (SQLite)
        -> Tools (search, files, code, GitHub)
        -> LLM client (Ollama default, llama.cpp optional, paid plugins off)
    -> Evolution loop
        -> study OSS + own repo
        -> propose patch
        -> test + smoke
        -> rollback or PR / auto-merge
        -> log
```

## Inference

`abdul.llm.factory.build_llm` selects a client from `ABDUL_PROVIDER`.

- `ollama` talks to `/api/chat`
- `llamacpp` talks to an OpenAI-compatible `/v1/chat/completions`
- `mock` is for tests
- `openai`, `grok`, and `anthropic` raise unless the matching `ABDUL_ENABLE_*` flag is true

No paid key is read unless a paid provider is explicitly enabled.

## Memory

SQLite stores sessions, messages, facts (with FTS5), and reminders under `data/abdul.sqlite`. The same database is reused across CLI and web sessions.

## Evolution safeguards

- Path allow-list
- File and line caps
- Tests before accept
- Startup smoke import
- Snapshot restore on failure
- Post-merge revert if the merged tree breaks
- JSON logs for every cycle
