"""Configuracoes da Sexta-Feira: schema, leitura, gravacao segura no .env e aplicacao.

Usado pelo menu de configuracao do desktop (PyQt6) e pelo painel web
(/api/v1/settings). Segredos (chaves/tokens) nunca sao devolvidos em texto
puro: o payload publico informa apenas `configured: true/false`.
"""

from __future__ import annotations

import os
import threading
from typing import Any

from . import autostart, config
from .log import get_logger

log = get_logger("sexta.config")

_LOCK = threading.Lock()

_TRUTHY = ("1", "true", "sim", "yes", "on")


def _f(
    key: str,
    label: str,
    kind: str,
    default: Any = "",
    *,
    help: str = "",
    options: list[tuple[str, str]] | None = None,
    dynamic: str = "",
    empty_label: str = "",
    restart: bool = False,
    special: str = "",
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "type": kind,
        "default": default,
        "help": help,
        "options": options or [],
        "dynamic": dynamic,
        "empty_label": empty_label,
        "restart": restart,
        "special": special,
    }


GROUPS: list[dict[str, Any]] = [
    {
        "id": "voz",
        "title": "Voz e microfone",
        "fields": [
            _f(
                "SEXTA_OUTPUT_DEVICE",
                "Onde a Sexta fala",
                "choice",
                "",
                dynamic="output",
                empty_label="Padrão do sistema (Windows)",
                help="Saída de som usada pela voz local (Piper). Use 'Testar voz no computador' para conferir.",
            ),
            _f(
                "SEXTA_INPUT_DEVICE",
                "Microfone",
                "choice",
                "",
                dynamic="input",
                empty_label="Padrão do sistema (Windows)",
                help="Microfone usado para ouvir 'Sexta'. Se falhar, ela volta ao padrão.",
            ),
            _f(
                "SEXTA_STT_MODEL",
                "Reconhecimento de voz",
                "choice",
                "small",
                options=[
                    ("small", "small — mais preciso (recomendado)"),
                    ("base", "base — mais rápido, menos preciso"),
                    ("tiny", "tiny — o mais rápido, menos preciso"),
                    ("medium", "medium — muito preciso, mais lento"),
                ],
                help="Modelo local do Whisper. Modelos menores respondem mais rápido.",
            ),
            _f(
                "SEXTA_PIPER_VOICE",
                "Voz local (Piper)",
                "string",
                "pt_BR-faber-medium",
                help="Voz masculina local em português (padrão pt_BR-faber-medium).",
            ),
            _f(
                "SEXTA_VOICE",
                "Voz de reserva (Edge TTS)",
                "choice",
                "pt-BR-AntonioNeural",
                options=[
                    ("pt-BR-AntonioNeural", "Antonio — masculina (padrão)"),
                    ("pt-BR-FabioNeural", "Fabio — masculina"),
                ],
                help="Usada no Telegram e como reserva se a voz local falhar.",
            ),
        ],
    },
    {
        "id": "cerebro",
        "title": "Cérebro",
        "fields": [
            _f(
                "SEXTA_PROVIDER",
                "Provedor",
                "choice",
                "auto",
                options=[
                    ("auto", "Automático (recomendado)"),
                    ("nvidia", "NVIDIA (nuvem)"),
                    ("openrouter", "OpenRouter (nuvem)"),
                    ("gemini", "Google Gemini (nuvem)"),
                    ("ollama", "Ollama (local)"),
                ],
                help="No automático: NVIDIA → OpenRouter → Gemini → Ollama, caindo para o próximo se falhar.",
            ),
            _f(
                "SEXTA_NVIDIA_REASONING",
                "Esforço de raciocínio (NVIDIA)",
                "choice",
                "none",
                options=[
                    ("none", "Resposta rápida (sem pensar)"),
                    ("low", "Pensar um pouco"),
                    ("medium", "Pensar mais"),
                    ("high", "Pensar muito (mais lento)"),
                    ("auto", "Padrão do modelo"),
                ],
                help="'Resposta rápida' deixa a Sexta falar em ~1 s; tarefas difíceis podem usar mais raciocínio.",
            ),
            _f(
                "NVIDIA_API_KEY",
                "Chave da NVIDIA (NVIDIA_API_KEY)",
                "secret",
                help="Grátis em https://build.nvidia.com. Deixe em branco para manter a atual.",
            ),
            _f(
                "SEXTA_MODEL",
                "Modelo NVIDIA",
                "string",
                "nvidia/nemotron-3.5-lightning-30b-a3b",
                help="Modelo usado quando o provedor é NVIDIA.",
            ),
            _f(
                "OPENROUTER_API_KEY",
                "Chave da OpenRouter",
                "secret",
                help="Opcional. Deixe em branco para manter a atual.",
            ),
            _f(
                "SEXTA_OPENROUTER_MODEL",
                "Modelo OpenRouter",
                "string",
                "openrouter/free",
            ),
            _f(
                "GEMINI_API_KEY",
                "Chave do Google Gemini",
                "secret",
                help="Opcional. Deixe em branco para manter a atual.",
            ),
            _f(
                "SEXTA_GEMINI_MODEL",
                "Modelo Gemini",
                "string",
                "gemini-2.5-flash",
            ),
            _f(
                "OLLAMA_HOST",
                "Endereço do Ollama local",
                "string",
                "http://127.0.0.1:11434",
            ),
            _f(
                "SEXTA_OLLAMA_MODEL",
                "Modelo local (Ollama)",
                "string",
                "qwen3.5:2b",
            ),
            _f(
                "SEXTA_OLLAMA_THINK",
                "Deixar o Ollama local pensar antes de responder",
                "bool",
                False,
                help="Desligado = respostas rápidas. Ligado = mais lento, melhor em tarefas difíceis.",
            ),
        ],
    },
    {
        "id": "integracoes",
        "title": "Integrações",
        "fields": [
            _f(
                "SEXTA_CITY",
                "Cidade padrão do clima",
                "string",
                "",
                help="Ex.: São Paulo. Vazio = localiza pelo IP.",
            ),
            _f(
                "SEXTA_NTFY_TOPIC",
                "Tópico do ntfy (push no celular)",
                "string",
                "",
                help="Tópico secreto assinado no app ntfy. Ex.: sexta-vinicius-7f3a9c",
            ),
            _f(
                "SEXTA_NTFY_URL",
                "Servidor ntfy",
                "string",
                "https://ntfy.sh",
            ),
            _f(
                "SEXTA_NTFY_TOKEN",
                "Token do ntfy (se o tópico for protegido)",
                "secret",
                help="Opcional. Deixe em branco para manter o atual.",
            ),
            _f(
                "SEXTA_DISCORD_WEBHOOK_URL",
                "Webhook do Discord",
                "secret",
                help="URL do webhook de um canal do Discord. Deixe em branco para manter a atual.",
            ),
            _f(
                "SEXTA_CALENDAR_ICS_URL",
                "Agenda (.ics)",
                "string",
                "",
                help="URL secreta .ics da Google Agenda/Outlook; várias separadas por vírgula.",
            ),
            _f(
                "SEXTA_HOME_ASSISTANT_URL",
                "Home Assistant — URL",
                "string",
                "",
                help="Ex.: http://homeassistant.local:8123",
            ),
            _f(
                "SEXTA_HOME_ASSISTANT_TOKEN",
                "Home Assistant — token",
                "secret",
                help="Token de longa duração do Home Assistant. Deixe em branco para manter o atual.",
            ),
            _f(
                "SEXTA_NOTES_DIR",
                "Pasta das notas markdown",
                "string",
                "",
                help="Vazio = data/notes. Pode apontar para um cofre Obsidian.",
            ),
            _f(
                "SEXTA_WEBHOOK_URL",
                "Webhook do seu outro programa",
                "string",
                "",
                help="URL que a Sexta chama (POST) para avisar/ordenar o seu outro software.",
            ),
            _f(
                "SEXTA_TELEGRAM_TOKEN",
                "Bot do Telegram — token",
                "secret",
                help="Token do @BotFather. Deixe em branco para manter o atual.",
            ),
            _f(
                "SEXTA_TELEGRAM_ALLOWED_IDS",
                "Telegram — IDs autorizados",
                "string",
                "",
                help="Chat IDs separados por vírgula. Sem isso o bot recusa mensagens.",
            ),
            _f(
                "SEXTA_TELEGRAM_VOICE",
                "Responder por áudio no Telegram",
                "bool",
                False,
            ),
        ],
    },
    {
        "id": "sistema",
        "title": "Sistema",
        "fields": [
            _f(
                "SEXTA_AUTOSTART",
                "Iniciar com o Windows",
                "bool",
                False,
                special="autostart",
                help="Abre o orbe, a voz e o painel junto com o Windows.",
            ),
            _f(
                "SEXTA_DESKTOP_SERVER",
                "Subir o painel web junto com o desktop",
                "bool",
                True,
                restart=True,
                help="Desligado, use 'sexta serve' para abrir o painel. Reinicie o desktop para aplicar.",
            ),
            _f(
                "SEXTA_PORT",
                "Porta do painel web",
                "int",
                8100,
                restart=True,
                help="Padrão 8100. Reinicie o desktop/servidor para aplicar.",
            ),
            _f(
                "SEXTA_ALLOW_DANGEROUS",
                "Permitir comandos perigosos",
                "bool",
                False,
                help="Atenção: permite apagar arquivos e comandos destrutivos. Mantenha desligado.",
            ),
        ],
    },
]

_BY_KEY: dict[str, dict[str, Any]] = {
    f["key"]: f for g in GROUPS for f in g["fields"]
}
SECRET_KEYS = {f["key"] for f in _BY_KEY.values() if f["type"] == "secret"}


def _env_file():
    return config.HOME / ".env"


def _device_options(kind: str, current: str) -> list[tuple[str, str]]:
    try:
        from . import voice

        devices = voice.list_output_devices() if kind == "output" else voice.list_input_devices()
    except Exception:  # noqa: BLE001
        devices = []
    return [(d["value"], d["label"]) for d in devices]


def _options_for(field: dict[str, Any], current: Any) -> list[tuple[str, str]]:
    dynamic = field.get("dynamic")
    if dynamic:
        opts: list[tuple[str, str]] = [("", field.get("empty_label") or "Padrão do sistema")]
        opts.extend(_device_options(dynamic, str(current or "")))
        if current not in (None, "") and str(current) not in {v for v, _ in opts}:
            opts.append((str(current), f"{current} (atual)"))
        return opts
    return list(field.get("options") or [])


def _raw_env(key: str) -> str:
    return os.environ.get(key, "") or ""


def _current_value(field: dict[str, Any]) -> Any:
    key = field["key"]
    kind = field["type"]
    if field.get("special") == "autostart":
        return bool(autostart.is_enabled())
    if key == "SEXTA_CALENDAR_ICS_URL":
        raw = _raw_env("SEXTA_CALENDAR_ICS_URL").strip()
        if raw:
            return raw
        return ",".join(config.CALENDAR_ICS_URLS)
    raw = os.environ.get(key)
    if kind == "bool":
        if raw is None or not raw.strip():
            return bool(field["default"])
        return raw.strip().lower() in _TRUTHY
    if raw is None or not raw.strip():
        return field["default"]
    if kind == "int":
        try:
            return int(raw.strip())
        except ValueError:
            return field["default"]
    return raw.strip()


def _public_field(field: dict[str, Any]) -> dict[str, Any]:
    key = field["key"]
    actual = _current_value(field)
    secret = field["type"] == "secret"
    out: dict[str, Any] = {
        "key": key,
        "label": field["label"],
        "type": field["type"],
        "help": field["help"],
        "restart": bool(field["restart"]),
        "secret": secret,
        "options": [
            {"value": v, "label": lbl}
            for v, lbl in _options_for(field, "" if secret else actual)
        ],
        "value": "" if secret else actual,
        "configured": bool(_raw_env(key).strip()) if secret else False,
    }
    if field.get("special"):
        out["special"] = field["special"]
    return out


def public_payload() -> dict[str, Any]:
    """Configuracoes atuais com segredos mascarados (nunca devolve chaves)."""
    return {
        "ok": True,
        "groups": [
            {"id": g["id"], "title": g["title"], "fields": [_public_field(f) for f in g["fields"]]}
            for g in GROUPS
        ],
        "env_file": str(_env_file()),
    }


def _env_line_value(value: str) -> str:
    # .env e lido como texto simples: sem quebras de linha; aspas sao removidas na leitura
    value = str(value).replace("\r", " ").replace("\n", " ").strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1]
    return value


def write_env_file(updates: dict[str, str]) -> None:
    """Atualiza/insere chaves no .env preservando comentarios e as demais linhas."""
    path = _env_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    pending = {k: _env_line_value(v) for k, v in updates.items()}
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in pending:
                out.append(f"{key}={pending.pop(key)}")
                continue
        out.append(line)
    for key, value in pending.items():
        out.append(f"{key}={value}")
    text = "\n".join(out).rstrip("\n") + "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _as_bool(value: Any, label: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in _TRUTHY or value.strip() == "1"
    raise ValueError(f"Valor invalido para {label}.")


def _normalize(field: dict[str, Any], value: Any) -> str:
    kind = field["type"]
    if kind == "bool":
        return "1" if _as_bool(value, field["label"]) else "0"
    if kind == "int":
        try:
            num = int(str(value).strip())
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field['label']}: informe um numero inteiro.") from exc
        if field["key"] == "SEXTA_PORT" and not (1 <= num <= 65535):
            raise ValueError("Porta do painel web: use um numero entre 1 e 65535.")
        return str(num)
    text = _env_line_value(value)
    if kind == "choice":
        opts = _options_for(field, _current_value(field))
        allowed = {v for v, _ in opts}
        if text not in allowed:
            # aceita o nome do aparelho (ex.: "LG TV") para dispositivos dinamicos
            names: set[str] = set()
            if field.get("dynamic"):
                try:
                    from . import voice

                    source = (
                        voice.list_output_devices()
                        if field["dynamic"] == "output"
                        else voice.list_input_devices()
                    )
                    names = {d["name"].strip().lower() for d in source}
                except Exception:  # noqa: BLE001
                    names = set()
            if not (field.get("dynamic") and text and text.lower() in names):
                raise ValueError(f"{field['label']}: opcao invalida.")
    elif field["type"] == "secret":
        if len(text) > 4000:
            raise ValueError(f"{field['label']}: valor muito longo.")
    else:
        if len(text) > 4000:
            raise ValueError(f"{field['label']}: valor muito longo.")
    return text


def apply_updates(values: dict[str, Any] | None = None, clear: list[str] | None = None) -> dict[str, Any]:
    """Valida e salva alteracoes no .env, recarrega config e aplica em tempo real."""
    values = values or {}
    clear = list(clear or [])
    unknown = [k for k in [*values.keys(), *clear] if k not in _BY_KEY]
    if unknown:
        raise ValueError(f"Configuracao desconhecida: {', '.join(sorted(set(unknown)))}")

    with _LOCK:
        before = {key: _current_value(field) for key, field in _BY_KEY.items()}
        before_raw = {key: _raw_env(key) for key in _BY_KEY if field_has_env(_BY_KEY[key])}
        env_updates: dict[str, str] = {}
        auto_target: bool | None = None
        touched: set[str] = set()

        for key, field in _BY_KEY.items():
            if field.get("special") == "autostart":
                if key in values or key in clear:
                    auto_target = (
                        False if key in clear else _as_bool(values.get(key), field["label"])
                    )
                    touched.add(key)
                continue
            if key in clear:
                if field["type"] == "secret":
                    env_updates[key] = ""
                    touched.add(key)
                elif key not in values:
                    # limpar campo comum = voltar ao padrao
                    env_updates[key] = ""
                    touched.add(key)
                continue
            if key not in values:
                continue
            raw_val = values[key]
            if field["type"] == "secret":
                text = _env_line_value(raw_val)
                if not text:
                    continue  # em branco = manter segredo atual
                env_updates[key] = _normalize(field, text)
                touched.add(key)
            else:
                env_updates[key] = _normalize(field, raw_val)
                touched.add(key)

        if "SEXTA_CALENDAR_ICS_URL" in env_updates:
            env_updates["SEXTA_CALENDAR_ICS_URLS"] = ""

        if env_updates:
            write_env_file(env_updates)
            for key, val in env_updates.items():
                os.environ[key] = val

        autostart_changed = False
        if auto_target is not None and auto_target != before.get("SEXTA_AUTOSTART"):
            if auto_target:
                autostart.enable()
            else:
                autostart.disable()
            autostart_changed = True

        config.reload()

        from . import voice

        if any(k in env_updates for k in ("SEXTA_OUTPUT_DEVICE", "SEXTA_INPUT_DEVICE")):
            voice.reset_devices()
        if any(k in env_updates for k in ("SEXTA_PIPER_VOICE", "SEXTA_STT_MODEL")):
            voice.reset_models()

        after = {key: _current_value(field) for key, field in _BY_KEY.items()}
        applied: list[str] = []
        restart_required: list[str] = []
        for key in sorted(touched):
            field = _BY_KEY[key]
            changed = (
                before[key] != after[key]
                or (field["type"] == "secret" and before_raw.get(key, "") != _raw_env(key))
                or (key == "SEXTA_AUTOSTART" and autostart_changed)
            )
            if changed:
                applied.append(field["label"])
                if field.get("restart"):
                    restart_required.append(field["label"])

        if restart_required:
            message = "Salvo. Reinicie o desktop para aplicar: " + ", ".join(restart_required) + "."
        elif applied:
            message = "Configuracoes salvas e aplicadas."
        else:
            message = "Nenhuma alteracao."

        log.info("Configuracoes atualizadas: %s", ", ".join(applied) or "nenhuma")

    return {
        "ok": True,
        "message": message,
        "applied": applied,
        "restart_required": restart_required,
        "settings": public_payload(),
    }


def field_has_env(field: dict[str, Any]) -> bool:
    return field.get("special") != "autostart"
