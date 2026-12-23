"""Bot do Telegram: controle remoto da Sexta-Feira pelo celular.

Uso:
    1. Crie um bot no @BotFather e coloque o token em SEXTA_TELEGRAM_TOKEN.
    2. Rode `sexta-telegram` e mande /start. O bot mostra o seu chat id.
    3. Coloque o id em SEXTA_TELEGRAM_ALLOWED_IDS (separado por virgula) e reinicie.
"""

from __future__ import annotations

import sys
import time

import httpx

from . import __version__, agents, config, scheduler
from .log import get_logger

log = get_logger("sexta.telegram")

HELP = (
    "Sexta-Feira online, senhor. Mande qualquer mensagem ou comando que eu resolvo. "
    "(/start para ver esta ajuda)"
)


def _split(text: str, size: int = 4000) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] or [""]


def send_message(api: str, chat_id: int, text: str) -> None:
    for part in _split(text):
        httpx.post(f"{api}/sendMessage", json={"chat_id": chat_id, "text": part}, timeout=20)


def send_voice(api: str, chat_id: int, text: str) -> None:
    from . import voice

    audio = voice.edge_mp3(text)
    if not audio:
        return
    httpx.post(
        f"{api}/sendVoice",
        data={"chat_id": chat_id},
        files={"voice": ("sexta.mp3", audio, "audio/mpeg")},
        timeout=60,
    )


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    if not config.TELEGRAM_TOKEN:
        print("SEXTA_TELEGRAM_TOKEN nao configurado no .env. Crie um bot no @BotFather e cole o token.")
        raise SystemExit(1)
    api = f"https://api.telegram.org/bot{config.TELEGRAM_TOKEN}"
    scheduler.start_scheduler()
    print(f"Sexta-Feira {__version__} no Telegram. Aguardando mensagens... (Ctrl+C para sair)")
    offset = 0
    while True:
        try:
            r = httpx.get(
                f"{api}/getUpdates",
                params={"offset": offset, "timeout": 30},
                timeout=45,
            )
            data = r.json()
            if not data.get("ok"):
                log.warning("getUpdates: %s", str(data)[:300])
                time.sleep(3)
                continue
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat_id = (msg.get("chat") or {}).get("id")
                text = (msg.get("text") or "").strip()
                if not chat_id or not text:
                    continue
                if config.TELEGRAM_ALLOWED_IDS and chat_id not in config.TELEGRAM_ALLOWED_IDS:
                    send_message(api, chat_id, "Desculpe, senhor. Este chat nao esta autorizado.")
                    log.warning("Chat nao autorizado: %s", chat_id)
                    continue
                if not config.TELEGRAM_ALLOWED_IDS:
                    send_message(
                        api,
                        chat_id,
                        f"Quase la, senhor. Coloque no .env:\nSEXTA_TELEGRAM_ALLOWED_IDS={chat_id}\n"
                        "e reinicie o bot para eu autorizar este chat.",
                    )
                    log.warning("Nenhum chat autorizado ainda. Chat id detectado: %s", chat_id)
                    continue
                if text.startswith("/start") or text.startswith("/help"):
                    send_message(api, chat_id, HELP)
                    continue
                log.info("Telegram %s: %r", chat_id, text[:120])
                try:
                    reply = agents.converse(text, session=f"telegram:{chat_id}")
                except Exception as exc:  # noqa: BLE001
                    log.exception("Erro no Telegram")
                    reply = f"Deu um erro, senhor: {exc}"
                send_message(api, chat_id, reply)
                if config.TELEGRAM_VOICE:
                    try:
                        send_voice(api, chat_id, reply)
                    except Exception as exc:  # noqa: BLE001
                        log.warning("Voz no Telegram falhou: %s", exc)
        except KeyboardInterrupt:
            print("\nAte logo, senhor.")
            break
        except Exception as exc:  # noqa: BLE001
            log.warning("Loop do Telegram: %s", exc)
            time.sleep(3)


if __name__ == "__main__":
    main()
