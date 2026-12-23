#!/usr/bin/env bash
# Instalador da Sexta-Feira para Linux/macOS.
# Uso: ./scripts/install.sh [--with-ollama] [--minimal]
set -euo pipefail

REPO="${SEXTA_REPO:-https://github.com/kokimotoghot/sexta-feira.git}"
FULL=1
WITH_OLLAMA=0
for arg in "$@"; do
  case "$arg" in
    --minimal) FULL=0 ;;
    --with-ollama) WITH_OLLAMA=1 ;;
  esac
done

echo "=== Sexta-Feira: instalador ==="

if ! command -v uv >/dev/null 2>&1; then
  echo "Instalando uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

if [ "$FULL" = "1" ]; then
  SPEC="sexta-feira[full] @ git+$REPO"
else
  SPEC="sexta-feira @ git+$REPO"
fi
echo "Instalando $SPEC ..."
uv tool install --force "$SPEC"
uv tool update-shell >/dev/null 2>&1 || true

mkdir -p "$HOME/.sexta"
if [ ! -f "$HOME/.sexta/.env" ]; then
  curl -fsSL "${REPO%.git}/raw/main/.env.example" -o "$HOME/.sexta/.env" || true
  echo "Criado ~/.sexta/.env — edite e coloque sua chave NVIDIA."
fi

echo "Baixando a voz local (Piper pt_BR-faber-medium)..."
sexta voice-download || "$HOME/.local/bin/sexta" voice-download

if [ "$WITH_OLLAMA" = "1" ]; then
  if ! command -v ollama >/dev/null 2>&1; then
    echo "Instale o Ollama em https://ollama.com/download e rode de novo."
  else
    ollama pull "${SEXTA_OLLAMA_MODEL:-qwen3.5:2b}"
  fi
fi

echo ""
echo "Pronto! Experimente: sexta ask \"ola\" | sexta serve | sexta desktop | sexta doctor"
