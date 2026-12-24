"""Servidor da Sexta-Feira: painel web (PWA), API de integracao e voz.

Endpoints publicos do painel:
    GET  /            painel web
    GET  /settings    tela de configuracoes do painel
    POST /chat        conversa {text, session}
    GET  /tts?text=   voz masculina pt-BR (Piper local; Edge TTS como reserva)
    GET  /health      status basico

Ponte para o outro programa do usuario (protegida por X-API-Key se SEXTA_API_TOKEN):
    POST   /api/v1/command      manda um comando para a Sexta e recebe a resposta
    POST   /api/v1/notify       pede para a Sexta avisar o usuario (toast + webhook)
    POST   /api/v1/reminder     agenda lembrete {text, when}
    GET    /api/v1/reminders    lista lembretes pendentes
    DELETE /api/v1/reminders/{id}
    POST   /api/v1/webhook-test dispara um ping no SEXTA_WEBHOOK_URL
    GET    /api/v1/status       provedores, ferramentas e papeis
    GET    /api/v1/settings     configuracoes atuais (segredos mascarados)
    PUT    /api/v1/settings     valida, salva no .env e aplica na hora
    POST   /api/v1/settings/test-voice  toca uma frase de teste no PC
"""

from __future__ import annotations

import asyncio
import secrets
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import edge_tts
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import NAME, __version__, agents, brain, config, integrations, memory, notify, scheduler, settings, tools
from .log import get_logger

log = get_logger("sexta.server")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    scheduler.start_scheduler()
    log.info("Servidor iniciado em http://%s:%s", config.HOST, config.PORT)
    yield


app = FastAPI(title=NAME, version=__version__, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------------ auth
def require_token(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    if not config.API_TOKEN:
        return
    token = x_api_key or ""
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not secrets.compare_digest(token, config.API_TOKEN):
        raise HTTPException(status_code=401, detail="Token invalido. Envie o cabecalho X-API-Key.")


# ------------------------------------------------------------------ modelos
class ChatIn(BaseModel):
    text: str
    session: str = "default"


class DelegateIn(BaseModel):
    role: str
    task: str


class NotifyIn(BaseModel):
    title: str = "Sexta-Feira"
    message: str


class ReminderIn(BaseModel):
    text: str
    when: str


class SettingsIn(BaseModel):
    values: dict[str, Any] = {}
    clear: list[str] = []


class VoiceTestIn(BaseModel):
    device: str | None = None
    text: str | None = None


# ------------------------------------------------------------------ painel
@app.get("/")
def index() -> FileResponse:
    return FileResponse(config.WEB / "index.html")


@app.get("/settings")
def settings_page() -> FileResponse:
    return FileResponse(config.WEB / "settings.html")


@app.get("/sw.js")
def service_worker() -> FileResponse:
    return FileResponse(config.WEB / "sw.js", media_type="application/javascript")


@app.get("/manifest.webmanifest")
def manifest() -> FileResponse:
    return FileResponse(config.WEB / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "name": NAME,
        "version": __version__,
        "tools": len(tools.TOOLS),
        "roles": list(agents.ROLES),
    }


@app.post("/chat")
def chat_endpoint(body: ChatIn) -> JSONResponse:
    try:
        reply = agents.converse(body.text, session=body.session or "web")
    except Exception as exc:  # noqa: BLE001
        log.exception("Erro no /chat")
        return JSONResponse({"error": str(exc)}, status_code=500)
    return JSONResponse({"reply": reply})


@app.post("/delegate")
def delegate(body: DelegateIn) -> JSONResponse:
    if body.role not in agents.ROLES or body.role == "orquestrador":
        return JSONResponse({"error": "papel invalido"}, status_code=400)
    try:
        return JSONResponse({"reply": agents.run_agent(body.role, body.task)})
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": str(exc)}, status_code=500)


@app.get("/tts")
async def tts(text: str) -> Response:
    text = text.strip()[:600]
    if not text:
        return Response(status_code=400)
    # 1) voz local Piper (WAV): rapida, offline e gratis
    try:
        from . import voice

        wav = await asyncio.to_thread(voice.synth_wav, text)
        if wav:
            return Response(wav, media_type="audio/wav")
    except Exception as exc:  # noqa: BLE001
        log.warning("TTS local (Piper) falhou, tentando Edge: %s", exc)
    # 2) fallback: Edge TTS (MP3, nuvem)
    audio = bytearray()
    try:
        communicate = edge_tts.Communicate(text, config.VOICE)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
    except Exception as exc:  # noqa: BLE001
        log.warning("Falha no TTS: %s", exc)
        return JSONResponse({"error": f"falha no TTS: {exc}"}, status_code=502)
    return Response(bytes(audio), media_type="audio/mpeg")


# ------------------------------------------------------------------ ponte /api/v1
@app.get("/api/v1/status", dependencies=[Depends(require_token)])
def api_status() -> dict:
    return {
        "ok": True,
        "name": NAME,
        "version": __version__,
        "providers": brain.provider_status(),
        "tools": sorted(tools.TOOLS),
        "roles": list(agents.ROLES),
        "webhook_configured": bool(config.WEBHOOK_URL),
        "api_token_required": bool(config.API_TOKEN),
        "integrations": integrations.status(),
    }


@app.post("/api/v1/command", dependencies=[Depends(require_token)])
def api_command(body: ChatIn) -> JSONResponse:
    try:
        reply = agents.converse(body.text, session=body.session or "api")
    except Exception as exc:  # noqa: BLE001
        log.exception("Erro no /api/v1/command")
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
    return JSONResponse({"ok": True, "reply": reply, "session": body.session or "api"})


@app.post("/api/v1/notify", dependencies=[Depends(require_token)])
def api_notify(body: NotifyIn) -> dict:
    result = notify.notify(body.title, body.message, event="external")
    return {"ok": True, "result": result}


@app.post("/api/v1/reminder", dependencies=[Depends(require_token)])
def api_reminder(body: ReminderIn) -> dict:
    result = tools.set_reminder(body.text, body.when)
    ok = not result.startswith("ERRO")
    return {"ok": ok, "result": result}


@app.get("/api/v1/reminders", dependencies=[Depends(require_token)])
def api_reminders() -> dict:
    rows = memory.list_reminders()
    return {
        "ok": True,
        "reminders": [
            {
                "id": r["id"],
                "due": r["due"],
                "due_iso": datetime.fromtimestamp(r["due"]).isoformat(timespec="minutes"),
                "text": r["text"],
            }
            for r in rows
        ],
    }


@app.delete("/api/v1/reminders/{rid}", dependencies=[Depends(require_token)])
def api_cancel_reminder(rid: int) -> dict:
    return {"ok": memory.cancel_reminder(rid)}


@app.post("/api/v1/webhook-test", dependencies=[Depends(require_token)])
def api_webhook_test() -> dict:
    if not config.WEBHOOK_URL:
        return {"ok": False, "error": "SEXTA_WEBHOOK_URL nao configurada"}
    sent = notify.send_webhook("ping", {"message": "Teste de integracao da Sexta-Feira."})
    return {"ok": sent}


@app.get("/api/v1/settings", dependencies=[Depends(require_token)])
def api_settings_get() -> dict:
    return settings.public_payload()


@app.put("/api/v1/settings", dependencies=[Depends(require_token)])
def api_settings_put(body: SettingsIn) -> JSONResponse:
    try:
        result = settings.apply_updates(body.values, body.clear)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    except Exception as exc:  # noqa: BLE001
        log.exception("Erro ao salvar configuracoes")
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
    return JSONResponse(result)


@app.post("/api/v1/settings/test-voice", dependencies=[Depends(require_token)])
def api_settings_test_voice(body: VoiceTestIn | None = None) -> JSONResponse:
    from . import voice

    text = ((body.text if body else None) or "").strip() or "Teste de voz da Sexta-Feira, senhor."
    device = body.device if body else None
    try:
        voice.speak(text[:300], device_wanted=device)
    except Exception as exc:  # noqa: BLE001
        log.warning("Teste de voz falhou: %s", exc)
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)
    return JSONResponse({"ok": True, "message": "Voz reproduzida no computador."})


# ------------------------------------------------------------------ estaticos
app.mount("/static", StaticFiles(directory=config.WEB), name="static")


# ------------------------------------------------------------------ execucao
def start_in_thread(host: str | None = None, port: int | None = None):
    """Sobe o servidor num thread (usado pelo app de desktop)."""
    import uvicorn

    cfg = uvicorn.Config(
        app,
        host=host or config.HOST,
        port=port or config.PORT,
        log_level="warning",
        # sem console (pythonw/atalho do desktop) o formatador colorido do uvicorn
        # quebra ao ler sys.stdout; usamos apenas o log em arquivo da Sexta.
        log_config=None,
    )
    server = uvicorn.Server(cfg)
    threading.Thread(target=server.run, daemon=True, name="sexta-web").start()
    return server


def main() -> None:
    import uvicorn

    scheduler.start_scheduler()
    uvicorn.run(app, host=config.HOST, port=config.PORT)


if __name__ == "__main__":
    main()
