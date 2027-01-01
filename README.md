# Abdul

Abdul is a local-first personal AI assistant. It chats, remembers across sessions, uses tools, and can propose tested improvements to its own GitHub repository.

Core inference runs on free open-source models through **Ollama** (default) or **llama.cpp**. Paid APIs such as Grok, OpenAI, or Anthropic are optional plugins and stay **off** unless you enable them. The app works with no paid keys.

## What you get

- CLI chat: `abdul chat`
- Local web UI: `abdul serve` → http://127.0.0.1:8080 (Gideon-style holographic HUD)
- Persistent SQLite memory for conversations, facts, and reminders
- Tools: DuckDuckGo/SearXNG web search, file read/write, Python execution, shell, GitHub
- Self-improvement loop with tests, rollback, change logs, and optional auto-merge

## Hardware

| Setup | RAM | Model | Notes |
| --- | --- | --- | --- |
| Minimum laptop | 8 GB | `qwen2.5:1.5b` (default) | CPU is enough. About 1–2 GB disk for the model. |
| Comfortable | 16 GB | `qwen2.5:7b` or `llama3.1:8b` | Better tool use and writing. |
| llama.cpp | same as above | any GGUF | Point `LLAMACPP_BASE_URL` at `llama-server`. |

A GPU is optional. The default 1.5B model is chosen so a normal laptop stays responsive.

## Install

One command from the repo root:

```bash
bash scripts/install.sh
```

That creates `.venv`, installs Abdul, copies `.env.example` to `.env`, and pulls the default Ollama model if Ollama is available.

Manual install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# Install Ollama from https://ollama.com/download
ollama pull qwen2.5:1.5b
```

Windows: use WSL, or run the same `pip install -e .` commands in PowerShell after installing Python and Ollama.

## Run

```bash
source .venv/bin/activate
abdul doctor          # check Ollama and config
abdul chat            # interactive CLI
abdul chat "Remember that my name is Abdallah"
abdul serve           # Gideon HUD on http://127.0.0.1:8080
abdul memory --query Abdallah
abdul evolve --dry-run
```

In chat, `/memory` lists stored facts, `/tick` shows due reminders, and `/quit` exits.

The web UI is a local holographic HUD: a particle core in the center, transcript on the left, and status, memory, tools, and evolution logs on the right. Type and press Enter, or hold **MIC** / **Ctrl+Space** to talk. Replies can be spoken with the browser voice. Turn on **Low power** on modest PCs. Three.js is vendored under `abdul/web/vendor/`, so the page works offline.

## Configuration

Copy `.env.example` to `.env`, or copy `config.example.yaml` to `config.yaml`. Environment variables win.

| Variable | Default | Meaning |
| --- | --- | --- |
| `ABDUL_PROVIDER` | `ollama` | `ollama`, `llamacpp`, or `mock` |
| `ABDUL_MODEL` | `qwen2.5:1.5b` | Local model name |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama server |
| `LLAMACPP_BASE_URL` | `http://127.0.0.1:8081` | llama.cpp OpenAI-compatible server |
| `ABDUL_AUTO_MERGE` | `true` | Merge self-improvement PRs after tests pass |
| `GITHUB_TOKEN` | empty | Needed to open and merge evolution PRs. If unset, Abdul will use `gh auth token` when the GitHub CLI is logged in. |
| `SEARXNG_URL` | empty | Optional free SearXNG instance; otherwise DuckDuckGo |
| `ABDUL_ENABLE_GROK` | `false` | Optional paid plugin |
| `ABDUL_ENABLE_OPENAI` | `false` | Optional paid plugin |
| `ABDUL_ENABLE_ANTHROPIC` | `false` | Optional paid plugin |

To use llama.cpp:

```bash
llama-server -m ./models/qwen2.5-1.5b-instruct.gguf --port 8081
ABDUL_PROVIDER=llamacpp ABDUL_MODEL=qwen2.5 abdul chat
```

Paid plugins stay disabled unless both the enable flag and `ABDUL_PROVIDER` are set. Leaving them off is the supported default.

## Tools

The agent can call:

- `web_search` / `fetch_url` — free web lookup
- `read_file` / `write_file` / `list_dir` — sandboxed to the workspace, home, and data dirs
- `run_python` / `run_shell` — local execution with timeouts; a few destructive shell patterns are blocked
- `remember` / `recall` / `add_reminder` — persistent memory
- `github_search` / `github_read` / `github_issues` — public GitHub, plus authenticated calls if `GITHUB_TOKEN` is set

Say things like “search the web for Ollama qwen2.5”, “write a note to notes.txt”, or “remember that I prefer short answers”.

## Self-improvement

Abdul can study open-source repositories, inspect its own code and tests, propose a small patch, apply it, run the test suite, and either keep or roll back the change.

```bash
abdul evolve --dry-run     # propose, test, log, then restore the tree
abdul evolve --apply       # keep a passing change, push a branch, open a PR
```

Loop:

1. Read local files and study configured open-source repos (default: Ollama and llama.cpp).
2. Ask the local model for a JSON proposal.
3. Apply only allow-listed paths (`abdul/`, `tests/`, `docs/`, `README.md`, and similar). Secrets and `data/` are blocked.
4. Run `pytest` and a startup smoke import.
5. If tests or startup fail, restore the original files automatically.
6. Write a JSON log under `evolution/logs/`.
7. On `--apply`, create a branch and pull request. If `ABDUL_AUTO_MERGE=true` (the default) and tests passed, merge the PR. If the merged tree fails tests or startup, revert.

Dry-run is the safe way to watch the loop. `--apply` needs `git`, `gh`, and a `GITHUB_TOKEN` with repo permissions.

GitHub Actions can run the same loop on a schedule (`.github/workflows/evolve.yml`). Auto-merge is controlled by `ABDUL_AUTO_MERGE`.

## Tests

```bash
source .venv/bin/activate
pytest -q
```

Tests mock the model. They do not need Ollama or any API key.

## Limits

- Small local models are weaker than frontier paid models, especially at long tool chains.
- Web search depends on DuckDuckGo or a SearXNG instance you provide.
- GitHub writes need a token. Public reads work without one, subject to rate limits.
- Self-improvement proposals are only as good as the local model; safeguards exist because of that.
- Shell and file tools act on the machine where Abdul runs. Keep the UI on localhost unless you add your own auth.

## License

Apache-2.0
