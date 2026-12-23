"""Agendador de lembretes: roda em segundo plano e dispara toast + webhook."""

from __future__ import annotations

import threading
import time

from . import memory, notify
from .log import get_logger

log = get_logger("sexta.scheduler")

_started = False
_lock = threading.Lock()


def _loop(stop: threading.Event) -> None:
    while not stop.wait(5.0):
        try:
            for rem in memory.due_reminders():
                memory.mark_reminder_notified(rem["id"])
                text = rem["text"]
                notify.notify("Sexta-Feira — lembrete", text, event="reminder")
                log.info("Lembrete #%s disparado: %s", rem["id"], text)
        except Exception:  # noqa: BLE001
            log.exception("Erro no agendador de lembretes")


def start_scheduler() -> None:
    """Inicia o thread do agendador uma unica vez por processo."""
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_loop, args=(threading.Event(),), name="sexta-scheduler", daemon=True).start()
    log.info("Agendador iniciado")
