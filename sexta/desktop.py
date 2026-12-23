"""Sexta-Feira como app nativo do Windows: orbe flutuante, bandeja e voz local.

Um processo so: a janela (PyQt6) no thread principal, a escuta/fala em um
thread, o agendador de lembretes e (opcional) o painel web em outro.

Uso:  sexta-desktop   (ou: uv run python -m sexta.desktop)
"""

from __future__ import annotations

import math
import re
import sys
import threading
import time
import webbrowser

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLabel,
    QMenu,
    QSystemTrayIcon,
    QWidget,
)

from . import agents, config, scheduler
from . import voice
from .log import get_logger

log = get_logger("sexta.desktop")

# Grafias que o Whisper costuma produzir para "Sexta"/"Sexta-Feira".
WAKE = re.compile(
    r"\b(sexta[\s-]?feira|sextafeira|sexta|sesta[\s-]?feira|sesta|friday|fridei)\b[\s,.!?]*",
    re.I,
)
STOP = re.compile(r"^\W*(pare|para|quieto|quieta|dorme|chega|silencio|silêncio)\b", re.I)


class Bridge(QObject):
    """Sinais do thread de voz para a interface."""

    state = pyqtSignal(str)   # idle | listening | thinking | speaking
    caption = pyqtSignal(str)


class VoiceLoop(threading.Thread):
    """Escuta continua: espera a palavra 'Sexta' e entao obedece o comando."""

    daemon = True

    def __init__(self, bridge: Bridge) -> None:
        super().__init__(name="sexta-voz")
        self.bridge = bridge
        self.stop = threading.Event()
        self.force = threading.Event()

    def _say(self, text: str) -> None:
        self.bridge.state.emit("speaking")
        self.bridge.caption.emit(text)
        try:
            voice.speak(text)
        except Exception as exc:  # noqa: BLE001
            log.warning("Falha ao falar: %s", exc)
        finally:
            self.bridge.state.emit("idle")

    def _command(self, text: str) -> None:
        log.info("Comando recebido: %r", text)
        self.bridge.state.emit("thinking")
        self.bridge.caption.emit("Voce: " + text)
        try:
            reply = agents.converse(text, session="desktop")
        except Exception as exc:  # noqa: BLE001
            log.exception("Erro no agente")
            reply = f"Deu um erro, senhor: {exc}"
        self._say(reply)

    def run(self) -> None:
        while not self.stop.is_set():
            try:
                if self.force.is_set():
                    self.force.clear()
                    self.bridge.state.emit("listening")
                    self.bridge.caption.emit("Pode falar, senhor.")
                    text = voice.listen_sentence()
                    log.info("Comando forcado: %r", text)
                    if text:
                        self._command(text)
                    continue
                # Fase 1: esperar alguem falar e procurar a palavra de ativacao.
                self.bridge.state.emit("idle")
                burst = voice.listen_once(max_s=3.5, silence_s=0.6, start_timeout_s=3600)
                if not len(burst):
                    continue
                text = voice.transcribe(burst)
                log.info("Burst ouvido: %r", text)
                m = WAKE.search(text)
                if not m:
                    continue
                log.info("Palavra de ativacao! resto=%r", text[m.end():])
                self.bridge.caption.emit("Te ouvi, senhor. Pode falar o comando...")
                rest = text[m.end():].strip(" ,.!?")
                # Fase 2: comando (o resto da frase ou a proxima fala).
                self.bridge.state.emit("listening")
                if len(rest) < 3:
                    rest = voice.listen_sentence()
                    log.info("Comando ouvido: %r", rest)
                if not rest:
                    continue
                if STOP.match(rest):
                    self._say("Como quiser, senhor. Fico em silencio.")
                    continue
                self._command(rest)
            except Exception as exc:  # noqa: BLE001
                log.warning("Loop de voz pausado: %s", exc)
                time.sleep(5.0)  # nunca deixa o thread de voz morrer


class Orb(QWidget):
    """A orbe flutuante: arrastavel, sempre no topo, animada por estado."""

    SIZE = 170

    def __init__(self, bridge: Bridge, caption: "Caption") -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.bridge = bridge
        self.caption = caption
        self.mode = "idle"
        self.angle = 0.0
        self.phase = 0.0
        self._drag: QPointF | None = None
        bridge.state.connect(self.set_mode)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.SIZE - 40, screen.bottom() - self.SIZE - 120)

    def set_mode(self, mode: str) -> None:
        self.mode = mode

    def _tick(self) -> None:
        speed = {"idle": 0.6, "listening": 2.2, "thinking": 5.0, "speaking": 3.2}.get(self.mode, 1.0)
        self.angle = (self.angle + speed) % 360
        self.phase += 0.12
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.SIZE / 2
        pulse = 1.0 + (0.09 if self.mode == "speaking" else 0.05) * math.sin(
            self.phase * (2.0 if self.mode in ("speaking", "listening") else 0.6)
        )
        r = self.SIZE * 0.30 * pulse
        # aneis girando
        for i, (rr, alpha, w) in enumerate(((0.46, 60, 2.0), (0.40, 35, 1.2))):
            p.setPen(QPen(QColor(255, 60, 50, alpha), w))
            rect = QRectF(c - self.SIZE * rr, c - self.SIZE * rr, self.SIZE * rr * 2, self.SIZE * rr * 2)
            start = int((self.angle * (1 if i == 0 else -1)) * 16)
            p.drawArc(rect, start, 110 * 16)
            p.drawArc(rect, start + 180 * 16, 110 * 16)
        # nucleo
        g = QRadialGradient(QPointF(c - r * 0.35, c - r * 0.35), r * 1.6)
        g.setColorAt(0.0, QColor(255, 210, 205))
        g.setColorAt(0.45, QColor(255, 59, 48))
        g.setColorAt(0.85, QColor(120, 15, 10))
        g.setColorAt(1.0, QColor(60, 5, 5, 220))
        p.setBrush(g)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(c, c), r, r)
        # brilho externo
        glow = QRadialGradient(QPointF(c, c), r * 2.4)
        glow.setColorAt(0.55, QColor(255, 59, 48, 0))
        glow.setColorAt(0.8, QColor(255, 59, 48, 40 if self.mode != "idle" else 22))
        glow.setColorAt(1.0, QColor(255, 59, 48, 0))
        p.setBrush(glow)
        p.drawEllipse(QPointF(c, c), r * 2.4, r * 2.4)

    # arrastar
    def mousePressEvent(self, ev) -> None:
        self._drag = ev.globalPosition() - QPointF(self.frameGeometry().topLeft())

    def mouseMoveEvent(self, ev) -> None:
        if self._drag is not None:
            self.move((ev.globalPosition() - self._drag).toPoint())
            self.caption.follow(self)

    def mouseReleaseEvent(self, _ev) -> None:
        self._drag = None


class Caption(QWidget):
    """Legenda discreta sob a orbe; some sozinha alguns segundos depois."""

    W, H = 440, 64

    def __init__(self, bridge: Bridge) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.W, self.H)
        self.label = QLabel("", self)
        self.label.setGeometry(10, 8, self.W - 20, self.H - 16)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setFont(QFont("Segoe UI", 9))
        self.label.setStyleSheet("color: #ffd8d5; background: transparent;")
        bridge.caption.connect(self.show_text)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def show_text(self, text: str) -> None:
        self.label.setText(text[:240])
        self.show()
        self.raise_()
        self._hide_timer.start(9000)

    def follow(self, orb: Orb) -> None:
        g = orb.frameGeometry()
        self.move(g.center().x() - self.W // 2, g.bottom())


def tray_icon() -> QIcon:
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QRadialGradient(QPointF(14, 13), 22)
    g.setColorAt(0.0, QColor(255, 200, 195))
    g.setColorAt(0.5, QColor(255, 59, 48))
    g.setColorAt(1.0, QColor(90, 8, 5))
    p.setBrush(g)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QRectF(4, 4, 24, 24))
    p.end()
    return QIcon(pix)


def _safe_say(text: str) -> None:
    try:
        voice.speak(text)
    except Exception as exc:  # noqa: BLE001
        log.warning("Falha ao falar: %s", exc)


def main() -> None:
    scheduler.start_scheduler()
    panel_url = f"http://{config.HOST}:{config.PORT}"
    if config.DESKTOP_SERVER:
        try:
            from . import server

            server.start_in_thread()
        except Exception as exc:  # noqa: BLE001
            log.warning("Painel web nao subiu: %s", exc)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    bridge = Bridge()
    caption = Caption(bridge)
    orb = Orb(bridge, caption)
    caption.follow(orb)
    orb.show()
    bridge.caption.emit("Sexta-Feira online. Diga 'Sexta' para falar comigo, senhor.")

    loop: VoiceLoop | None = None
    if voice.has_microphone():
        loop = VoiceLoop(bridge)
        loop.start()
    else:
        log.warning("Nenhum microfone encontrado; escuta por voz desativada")
        QTimer.singleShot(
            600,
            lambda: bridge.caption.emit(
                "Microfone nao encontrado, senhor. Use o painel web ou o menu 'Digitar comando'."
            ),
        )

    def ask_text() -> None:
        text, ok = QInputDialog.getText(None, "Sexta-Feira", "O que o senhor deseja?")
        if not ok or not text.strip():
            return

        def work() -> None:
            bridge.state.emit("thinking")
            bridge.caption.emit("Voce: " + text)
            try:
                reply = agents.converse(text, session="desktop")
            except Exception as exc:  # noqa: BLE001
                reply = f"Deu um erro, senhor: {exc}"
            bridge.state.emit("speaking")
            bridge.caption.emit(reply)
            _safe_say(reply)
            bridge.state.emit("idle")

        threading.Thread(target=work, daemon=True).start()

    tray = QSystemTrayIcon(tray_icon())
    menu = QMenu()
    act_listen = QAction("Ouvir agora (sem dizer 'Sexta')")
    act_listen.setEnabled(loop is not None)
    if loop is not None:
        act_listen.triggered.connect(loop.force.set)
    act_text = QAction("Digitar comando...")
    act_text.triggered.connect(ask_text)
    act_panel = QAction("Abrir painel web")
    act_panel.triggered.connect(lambda: webbrowser.open(panel_url))
    act_quit = QAction("Sair")
    act_quit.triggered.connect(app.quit)
    menu.addAction(act_listen)
    menu.addAction(act_text)
    menu.addAction(act_panel)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.setToolTip("Sexta-Feira — clique para falar")
    tray.show()

    app.exec()
    if loop is not None:
        loop.stop.set()


if __name__ == "__main__":
    main()
