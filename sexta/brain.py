"""O cerebro da Sexta-Feira: roteador de provedores compativeis com ferramentas.

Ordem padrao (SEXTA_PROVIDER=auto):
    NVIDIA NIM -> OpenRouter -> Gemini -> Ollama (local)
Se o provedor da frente falhar (rede, limite, chave), tenta o proximo
automaticamente. A resposta e sempre a mensagem do assistente no formato
OpenAI: {"role": "assistant", "content": str, "tool_calls": [...]}.
"""

from __future__ import annotations

import json
from typing import Any, Callable

import httpx

from . import config
from .log import get_logger

log = get_logger("sexta.brain")
_TIMEOUT = httpx.Timeout(180.0, connect=10.0)


class BrainError(Exception):
    pass


# ------------------------------------------------------------------ providers
def _openai_compatible(
    name: str,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict],
    tools: list[dict] | None,
    temperature: float,
    max_tokens: int,
    extra: dict[str, Any] | None = None,
) -> dict:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if extra:
        payload.update(extra)
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        r = httpx.post(
            f"{base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=_TIMEOUT,
        )
        if r.status_code == 400 and extra and "Unsupported" in r.text:
            # modelo sem suporte a esses parametros (ex.: reasoning_effort): tenta limpo
            for key in extra:
                payload.pop(key, None)
            r = httpx.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=_TIMEOUT,
            )
        if r.status_code >= 400:
            raise BrainError(f"{name} HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
    except httpx.HTTPError as exc:
        raise BrainError(f"falha de conexao com {name}: {exc}") from exc
    choices = data.get("choices") or []
    if not choices:
        raise BrainError(f"{name} respondeu sem choices: {str(data)[:300]}")
    return _normalize_message(choices[0].get("message") or {})


def _ollama(model: str, messages: list[dict], tools: list[dict] | None,
            temperature: float, max_tokens: int) -> dict:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": temperature, "num_predict": max_tokens},
        "think": config.OLLAMA_THINK,
    }
    if tools:
        payload["tools"] = tools
    try:
        r = httpx.post(f"{config.OLLAMA_HOST}/api/chat", json=payload, timeout=_TIMEOUT)
        if r.status_code >= 400:
            raise BrainError(f"ollama HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
    except httpx.HTTPError as exc:
        raise BrainError(f"Ollama local indisponivel em {config.OLLAMA_HOST}: {exc}") from exc
    return _normalize_message(data.get("message") or {})


def _normalize_message(msg: dict) -> dict:
    """Garante arguments como string JSON (Ollama as vezes devolve objeto)."""
    calls = msg.get("tool_calls") or []
    norm_calls = []
    for i, call in enumerate(calls):
        fn = call.get("function") or {}
        args = fn.get("arguments")
        if not isinstance(args, str):
            args = json.dumps(args or {}, ensure_ascii=False)
        norm_calls.append(
            {
                "id": call.get("id") or f"call_{i}",
                "type": "function",
                "function": {"name": fn.get("name", ""), "arguments": args},
            }
        )
    return {
        "role": "assistant",
        "content": (msg.get("content") or "").strip(),
        "tool_calls": norm_calls,
    }


def _candidates() -> list[tuple[str, Callable[..., dict]]]:
    """Monta a fila de provedores conforme chaves configuradas."""
    extra_nvidia: dict[str, Any] = {}
    if config.NVIDIA_REASONING and config.NVIDIA_REASONING not in ("auto", "default"):
        extra_nvidia["reasoning_effort"] = config.NVIDIA_REASONING

    def call_nvidia(messages, tools, temperature, max_tokens):
        return _openai_compatible(
            "nvidia", config.NVIDIA_BASE_URL, config.NVIDIA_API_KEY, config.MODEL,
            messages, tools, temperature, max_tokens, extra=extra_nvidia,
        )

    def call_openrouter(messages, tools, temperature, max_tokens):
        return _openai_compatible(
            "openrouter", config.OPENROUTER_BASE_URL, config.OPENROUTER_API_KEY,
            config.OPENROUTER_MODEL, messages, tools, temperature, max_tokens,
        )

    def call_gemini(messages, tools, temperature, max_tokens):
        return _openai_compatible(
            "gemini", config.GEMINI_BASE_URL, config.GEMINI_API_KEY,
            config.GEMINI_MODEL, messages, tools, temperature, max_tokens,
        )

    def call_ollama(messages, tools, temperature, max_tokens):
        return _ollama(config.OLLAMA_MODEL, messages, tools, temperature, max_tokens)

    available: list[tuple[str, Callable[..., dict]]] = []
    if config.NVIDIA_API_KEY:
        available.append(("nvidia", call_nvidia))
    if config.OPENROUTER_API_KEY:
        available.append(("openrouter", call_openrouter))
    if config.GEMINI_API_KEY:
        available.append(("gemini", call_gemini))
    available.append(("ollama", call_ollama))

    wanted = config.PROVIDER
    if wanted and wanted != "auto":
        first = [p for p in available if p[0] == wanted]
        rest = [p for p in available if p[0] != wanted]
        if first:
            return first + rest
        raise BrainError(
            f"SEXTA_PROVIDER={wanted} mas o provedor nao esta configurado "
            "(verifique a chave/endpoint no .env)."
        )
    return available


def chat(
    messages: list[dict],
    tools: list[dict] | None = None,
    temperature: float = 0.4,
    max_tokens: int = 2048,
) -> dict:
    """Uma rodada de conversa com fallback automatico entre provedores."""
    errors: list[str] = []
    for name, fn in _candidates():
        try:
            msg = fn(messages, tools, temperature, max_tokens)
            log.info("Resposta via provedor=%s", name)
            return msg
        except BrainError as exc:
            log.warning("Provedor %s falhou: %s", name, exc)
            errors.append(f"{name}: {exc}")
    raise BrainError("Nenhum provedor respondeu. " + " | ".join(errors))


def provider_status() -> list[dict]:
    """Resumo dos provedores para o comando `sexta doctor`."""
    out = []
    out.append(
        {
            "name": "nvidia",
            "configured": bool(config.NVIDIA_API_KEY),
            "model": config.MODEL,
            "detail": "nuvem (principal)" if config.NVIDIA_API_KEY else "sem NVIDIA_API_KEY",
        }
    )
    out.append(
        {
            "name": "openrouter",
            "configured": bool(config.OPENROUTER_API_KEY),
            "model": config.OPENROUTER_MODEL,
            "detail": "nuvem (opcional)" if config.OPENROUTER_API_KEY else "sem OPENROUTER_API_KEY",
        }
    )
    out.append(
        {
            "name": "gemini",
            "configured": bool(config.GEMINI_API_KEY),
            "model": config.GEMINI_MODEL,
            "detail": "nuvem (opcional)" if config.GEMINI_API_KEY else "sem GEMINI_API_KEY",
        }
    )
    try:
        r = httpx.get(f"{config.OLLAMA_HOST}/api/tags", timeout=1.5)
        models = [m.get("name", "") for m in (r.json().get("models") or [])]
        has = any(m == config.OLLAMA_MODEL or m.startswith(config.OLLAMA_MODEL.split(":")[0]) for m in models)
        detail = (
            f"rodando; modelo {config.OLLAMA_MODEL} {'presente' if has else 'ausente (ollama pull ' + config.OLLAMA_MODEL + ')'}"
            if r.status_code < 400
            else f"HTTP {r.status_code}"
        )
        out.append(
            {
                "name": "ollama",
                "configured": has,
                "model": config.OLLAMA_MODEL,
                "detail": f"local ({detail})",
            }
        )
    except httpx.HTTPError:
        out.append(
            {
                "name": "ollama",
                "configured": False,
                "model": config.OLLAMA_MODEL,
                "detail": "local (servico parado ou nao instalado)",
            }
        )
    return out
