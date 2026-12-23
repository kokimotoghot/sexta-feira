"""Log simples em arquivo (data/sexta.log) usado por todos os modulos."""

from __future__ import annotations

import logging

from .config import DATA

_FORMAT = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")


def get_logger(name: str = "sexta") -> logging.Logger:
    log = logging.getLogger(name)
    if not log.handlers:
        log.setLevel(logging.INFO)
        handler = logging.FileHandler(DATA / "sexta.log", encoding="utf-8")
        handler.setFormatter(_FORMAT)
        log.addHandler(handler)
        log.propagate = False
    return log
