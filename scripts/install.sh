#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
MODEL="${ABDUL_MODEL:-qwen2.5:1.5b}"
GGUF_URL="${ABDUL_GGUF_URL:-https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf}"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Python 3.11+ is required."
  exit 1
fi

if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"

if [ ! -f .env ]; then
  cp .env.example .env
fi

ensure_ollama() {
  if ! command -v ollama >/dev/null 2>&1; then
    echo "Ollama is not installed. Install it from https://ollama.com/download"
    return 1
  fi
  if ! curl -fsS http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
    echo "Starting Ollama..."
    ollama serve >/tmp/abdul-ollama.log 2>&1 &
    sleep 2
  fi
}

import_gguf() {
  mkdir -p data/models
  local gguf="data/models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
  if [ ! -f "$gguf" ]; then
    echo "Downloading open-weight GGUF from Hugging Face..."
    curl -L --fail --retry 4 --retry-delay 4 -o "$gguf" "$GGUF_URL"
  fi
  cat > data/models/Modelfile <<EOF
FROM ${ROOT}/${gguf}
PARAMETER temperature 0.2
EOF
  ollama create "$MODEL" -f data/models/Modelfile
}

if ensure_ollama; then
  if ollama list | awk 'NR>1 {print $1}' | grep -qx "$MODEL"; then
    echo "Model $MODEL already present."
  else
    echo "Pulling default model $MODEL ..."
    if ! ollama pull "$MODEL"; then
      echo "Ollama pull failed; importing a Hugging Face GGUF instead."
      import_gguf
    fi
  fi
fi

echo
echo "Abdul is installed."
echo "  source .venv/bin/activate"
echo "  abdul doctor"
echo "  abdul chat"
echo "  abdul serve    # http://127.0.0.1:8080"
echo "  abdul evolve --dry-run"
