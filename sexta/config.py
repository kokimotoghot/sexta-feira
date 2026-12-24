"""Configuracao da Sexta-Feira: le .env sem dependencias externas.

Ordem de resolucao da pasta de dados (SEXTA_HOME):
1. variavel de ambiente SEXTA_HOME;
2. a raiz do repositorio, quando rodando direto do codigo-fonte;
3. ~/.sexta, quando instalada como ferramenta (uv tool / pipx).
"""

from __future__ import annotations

import os
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PKG_DIR.parent


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _home() -> Path:
    env = os.environ.get("SEXTA_HOME")
    if env:
        return Path(env).expanduser()
    if (PROJECT_ROOT / "pyproject.toml").exists():
        return PROJECT_ROOT
    return Path.home() / ".sexta"


def flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "sim", "yes", "on")


HOME = _home()
_load_env(HOME / ".env")

DATA = HOME / "data"
WEB = PKG_DIR / "web"
DATA.mkdir(parents=True, exist_ok=True)

# --- Cerebro nuvem (NVIDIA NIM, compativel com OpenAI) ---
NVIDIA_API_KEY = os.environ.get("NVIDIA_API_KEY", "")
NVIDIA_BASE_URL = os.environ.get("SEXTA_NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
MODEL = os.environ.get("SEXTA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
# Esforco de raciocinio dos modelos NVIDIA: "none" responde na hora (padrao);
# use "low"/"medium"/"high" para tarefas dificeis, ou "auto" para o padrao do modelo.
NVIDIA_REASONING = os.environ.get("SEXTA_NVIDIA_REASONING", "none").strip().lower()

# --- Provedores opcionais ---
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_MODEL = os.environ.get("SEXTA_OPENROUTER_MODEL", "openrouter/free")

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
GEMINI_MODEL = os.environ.get("SEXTA_GEMINI_MODEL", "gemini-2.5-flash")

# --- Cerebro local (Ollama) ---
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("SEXTA_OLLAMA_MODEL", "qwen3.5:2b")
# false = respostas rapidas (sem cadeia de raciocinio do qwen3.5); true = deixa pensar
OLLAMA_THINK = flag("SEXTA_OLLAMA_THINK", False)

# auto | nvidia | openrouter | gemini | ollama
PROVIDER = os.environ.get("SEXTA_PROVIDER", "auto").strip().lower()

# --- Voz ---
VOICE = os.environ.get("SEXTA_VOICE", "pt-BR-AntonioNeural")
PIPER_VOICE = os.environ.get("SEXTA_PIPER_VOICE", "pt_BR-faber-medium")
STT_MODEL = os.environ.get("SEXTA_STT_MODEL", "small")
# Saida de audio para a voz local: vazio = padrao do Windows; aceita indice (ex.: 4)
# ou parte do nome (ex.: "LG TV", "Alto-falantes"). Veja com: sexta audio-devices
OUTPUT_DEVICE = os.environ.get("SEXTA_OUTPUT_DEVICE", "").strip()

# --- Servidor ---
HOST = os.environ.get("SEXTA_HOST", "127.0.0.1")
PORT = int(os.environ.get("SEXTA_PORT", "8100"))
API_TOKEN = os.environ.get("SEXTA_API_TOKEN", "")

# --- Integracao ---
WEBHOOK_URL = os.environ.get("SEXTA_WEBHOOK_URL", "")
TELEGRAM_TOKEN = os.environ.get("SEXTA_TELEGRAM_TOKEN", "")
TELEGRAM_VOICE = flag("SEXTA_TELEGRAM_VOICE", False)
TELEGRAM_ALLOWED_IDS = {
    int(x) for x in os.environ.get("SEXTA_TELEGRAM_ALLOWED_IDS", "").replace(";", ",").split(",")
    if x.strip().lstrip("-").isdigit()
}

# --- Seguranca / desktop ---
ALLOW_DANGEROUS = flag("SEXTA_ALLOW_DANGEROUS", False)
DESKTOP_SERVER = flag("SEXTA_DESKTOP_SERVER", True)

# --- Integracoes gratuitas (todas opcionais) ---
# ntfy.sh: notificacoes push gratuitas no celular (instale o app ntfy e assine o topico)
NTFY_URL = os.environ.get("SEXTA_NTFY_URL", "https://ntfy.sh").rstrip("/")
NTFY_TOPIC = os.environ.get("SEXTA_NTFY_TOPIC", "").strip().strip("/")
NTFY_TOKEN = os.environ.get("SEXTA_NTFY_TOKEN", "").strip()

# Discord: webhook de canal (Configuracoes do canal > Integracoes > Webhooks)
DISCORD_WEBHOOK_URL = os.environ.get("SEXTA_DISCORD_WEBHOOK_URL", "").strip()

# Clima (Open-Meteo, sem chave). Se vazio, tenta localizar por IP.
CITY = os.environ.get("SEXTA_CITY", "").strip()

# Agenda: URL(s) .ics (Google Agenda > Configuracoes > Endereco secreto em formato iCal)
CALENDAR_ICS_URLS = [
    u.strip()
    for u in os.environ.get(
        "SEXTA_CALENDAR_ICS_URLS", os.environ.get("SEXTA_CALENDAR_ICS_URL", "")
    ).replace(";", ",").split(",")
    if u.strip()
]

# Home Assistant (open source, roda na rede local): URL e token de longa duracao
HOME_ASSISTANT_URL = os.environ.get("SEXTA_HOME_ASSISTANT_URL", "").strip().rstrip("/")
HOME_ASSISTANT_TOKEN = os.environ.get("SEXTA_HOME_ASSISTANT_TOKEN", "").strip()

# Notas em markdown (pode apontar para uma pasta do Obsidian)
NOTES_DIR = Path(os.environ.get("SEXTA_NOTES_DIR") or (DATA / "notes")).expanduser()
