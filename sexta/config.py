"""Configuracao da Sexta-Feira: le .env sem dependencias externas.

Ordem de resolucao da pasta de dados (SEXTA_HOME):
1. variavel de ambiente SEXTA_HOME;
2. a raiz do repositorio, quando rodando direto do codigo-fonte;
3. ~/.sexta, quando instalada como ferramenta (uv tool / pipx).

`reload()` recalcula todos os valores a partir de `os.environ` (usado pelo
menu de configuracoes depois de salvar o .env, sem reiniciar o app).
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


HOME = _home()
_load_env(HOME / ".env")

DATA = HOME / "data"
WEB = PKG_DIR / "web"
DATA.mkdir(parents=True, exist_ok=True)

# Preenchidos por reload() (chame reload() para reler as variaveis de ambiente).
NVIDIA_API_KEY = ""
NVIDIA_BASE_URL = ""
MODEL = ""
NVIDIA_REASONING = ""
OPENROUTER_API_KEY = ""
OPENROUTER_BASE_URL = ""
OPENROUTER_MODEL = ""
GEMINI_API_KEY = ""
GEMINI_BASE_URL = ""
GEMINI_MODEL = ""
OLLAMA_HOST = ""
OLLAMA_MODEL = ""
OLLAMA_THINK = False
PROVIDER = ""
VOICE = ""
PIPER_VOICE = ""
STT_MODEL = ""
OUTPUT_DEVICE = ""
INPUT_DEVICE = ""
HOST = ""
PORT = 8100
API_TOKEN = ""
WEBHOOK_URL = ""
TELEGRAM_TOKEN = ""
TELEGRAM_VOICE = False
TELEGRAM_ALLOWED_IDS: set[int] = set()
ALLOW_DANGEROUS = False
DESKTOP_SERVER = True
NTFY_URL = ""
NTFY_TOPIC = ""
NTFY_TOKEN = ""
DISCORD_WEBHOOK_URL = ""
CITY = ""
CALENDAR_ICS_URLS: list[str] = []
HOME_ASSISTANT_URL = ""
HOME_ASSISTANT_TOKEN = ""
NOTES_DIR = DATA / "notes"


def _s(name: str, default: str = "") -> str:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip()


def _f(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "sim", "yes", "on")


def flag(name: str, default: bool = False) -> bool:
    return _f(name, default)


def reload() -> None:
    """Recalcula todas as configuracoes a partir de os.environ."""
    global NVIDIA_API_KEY, NVIDIA_BASE_URL, MODEL, NVIDIA_REASONING
    global OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_MODEL
    global GEMINI_API_KEY, GEMINI_BASE_URL, GEMINI_MODEL
    global OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_THINK, PROVIDER
    global VOICE, PIPER_VOICE, STT_MODEL, OUTPUT_DEVICE, INPUT_DEVICE
    global HOST, PORT, API_TOKEN, WEBHOOK_URL
    global TELEGRAM_TOKEN, TELEGRAM_VOICE, TELEGRAM_ALLOWED_IDS
    global ALLOW_DANGEROUS, DESKTOP_SERVER
    global NTFY_URL, NTFY_TOPIC, NTFY_TOKEN, DISCORD_WEBHOOK_URL, CITY
    global CALENDAR_ICS_URLS, HOME_ASSISTANT_URL, HOME_ASSISTANT_TOKEN, NOTES_DIR

    # --- Cerebro nuvem (NVIDIA NIM, compativel com OpenAI) ---
    NVIDIA_API_KEY = _s("NVIDIA_API_KEY")
    NVIDIA_BASE_URL = _s("SEXTA_NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
    MODEL = _s("SEXTA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")
    # none = responde na hora; low/medium/high = pensa mais; auto = padrao do modelo
    NVIDIA_REASONING = _s("SEXTA_NVIDIA_REASONING", "none").lower()

    # --- Provedores opcionais ---
    OPENROUTER_API_KEY = _s("OPENROUTER_API_KEY")
    OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL = _s("SEXTA_OPENROUTER_MODEL", "openrouter/free")

    GEMINI_API_KEY = _s("GEMINI_API_KEY")
    GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
    GEMINI_MODEL = _s("SEXTA_GEMINI_MODEL", "gemini-2.5-flash")

    # --- Cerebro local (Ollama) ---
    OLLAMA_HOST = _s("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    OLLAMA_MODEL = _s("SEXTA_OLLAMA_MODEL", "qwen3.5:2b")
    # false = respostas rapidas (sem cadeia de raciocinio); true = deixa pensar
    OLLAMA_THINK = _f("SEXTA_OLLAMA_THINK", False)

    # auto | nvidia | openrouter | gemini | ollama
    PROVIDER = _s("SEXTA_PROVIDER", "auto").lower()

    # --- Voz ---
    VOICE = _s("SEXTA_VOICE", "pt-BR-AntonioNeural")
    PIPER_VOICE = _s("SEXTA_PIPER_VOICE", "pt_BR-faber-medium")
    STT_MODEL = _s("SEXTA_STT_MODEL", "small")
    # Saida/entrada de audio: vazio = padrao do Windows; indice (ex.: 4) ou parte do nome
    OUTPUT_DEVICE = _s("SEXTA_OUTPUT_DEVICE", "")
    INPUT_DEVICE = _s("SEXTA_INPUT_DEVICE", "")

    # --- Servidor ---
    HOST = _s("SEXTA_HOST", "127.0.0.1")
    try:
        PORT = int(_s("SEXTA_PORT", "8100"))
    except ValueError:
        PORT = 8100
    API_TOKEN = _s("SEXTA_API_TOKEN")

    # --- Integracao ---
    WEBHOOK_URL = _s("SEXTA_WEBHOOK_URL")
    TELEGRAM_TOKEN = _s("SEXTA_TELEGRAM_TOKEN")
    TELEGRAM_VOICE = _f("SEXTA_TELEGRAM_VOICE", False)
    TELEGRAM_ALLOWED_IDS = {
        int(x) for x in _s("SEXTA_TELEGRAM_ALLOWED_IDS").replace(";", ",").split(",")
        if x.strip().lstrip("-").isdigit()
    }

    # --- Seguranca / desktop ---
    ALLOW_DANGEROUS = _f("SEXTA_ALLOW_DANGEROUS", False)
    DESKTOP_SERVER = _f("SEXTA_DESKTOP_SERVER", True)

    # --- Integracoes gratuitas (todas opcionais) ---
    NTFY_URL = _s("SEXTA_NTFY_URL", "https://ntfy.sh").rstrip("/")
    NTFY_TOPIC = _s("SEXTA_NTFY_TOPIC").strip("/")
    NTFY_TOKEN = _s("SEXTA_NTFY_TOKEN")
    DISCORD_WEBHOOK_URL = _s("SEXTA_DISCORD_WEBHOOK_URL")
    CITY = _s("SEXTA_CITY")
    CALENDAR_ICS_URLS = [
        u.strip()
        for u in _s("SEXTA_CALENDAR_ICS_URLS", _s("SEXTA_CALENDAR_ICS_URL")).replace(";", ",").split(",")
        if u.strip()
    ]
    HOME_ASSISTANT_URL = _s("SEXTA_HOME_ASSISTANT_URL").rstrip("/")
    HOME_ASSISTANT_TOKEN = _s("SEXTA_HOME_ASSISTANT_TOKEN")
    NOTES_DIR = Path(_s("SEXTA_NOTES_DIR") or (DATA / "notes")).expanduser()


reload()
