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
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)

from . import agents, config, scheduler
from . import voice
from .log import get_logger

log = get_logger("sexta.desktop")

# Grafias que o Whisper costuma produzir para "Sexta"/"Sexta-Feira".
WAKE = re.compile(
    r"\b(sexta[\s-]?feira|sextafeira|sexta|sesta[\s-]?feira|sesta|seja[\s-]?feira|friday|fridei)\b[\s,.!?]*",
    re.I,
)
STOP = re.compile(r"^\W*(pare|para|quieto|quieta|dorme|chega|silencio|silêncio)\b", re.I)


class Bridge(QObject):
    """Sinais do thread de voz para a interface."""

    state = pyqtSignal(str)   # idle | listening | thinking | speaking
    caption = pyqtSignal(str)
    listen_requested = pyqtSignal()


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
    """Orbe flutuante: vidro escuro, aneis animados e cor por estado.

    Clique = falar agora; arrastar = mover pela tela.
    """

    SIZE = 136
    PALETTE = {
        "idle": (232, 72, 84),        # carmim
        "listening": (64, 200, 255),  # ciano
        "thinking": (176, 132, 255),  # violeta
        "speaking": (255, 152, 72),   # ambar
    }

    def __init__(self, bridge: Bridge, caption: "Caption") -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Sexta-Feira — clique para falar, arraste para mover, botão direito para configurações")
        self.bridge = bridge
        self.caption = caption
        self.menu: QMenu | None = None
        self.mode = "idle"
        self.angle = 0.0
        self.phase = 0.0
        self._hover = False
        self._col = [float(v) for v in self.PALETTE["idle"]]
        self._press_global: QPointF | None = None
        self._drag_offset: QPointF | None = None
        self._dragged = False
        bridge.state.connect(self.set_mode)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.SIZE - 28, screen.bottom() - self.SIZE - 96)

    def set_mode(self, mode: str) -> None:
        self.mode = mode if mode in self.PALETTE else "idle"

    def _tick(self) -> None:
        speed = {"idle": 0.5, "listening": 2.6, "thinking": 5.2, "speaking": 3.0}.get(self.mode, 0.7)
        self.angle = (self.angle + speed) % 360
        self.phase += 0.11
        target = self.PALETTE.get(self.mode, self.PALETTE["idle"])
        for i in range(3):
            self._col[i] += (target[i] - self._col[i]) * 0.16
        self.update()

    @staticmethod
    def _rgba(rgb: tuple[float, float, float], alpha: float) -> QColor:
        return QColor(int(rgb[0]), int(rgb[1]), int(rgb[2]), max(0, min(255, int(alpha))))

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.SIZE
        c = QPointF(s / 2, s / 2)
        col = (self._col[0], self._col[1], self._col[2])
        active = self.mode != "idle"
        breathe = math.sin(self.phase * (1.8 if active else 0.7))

        # halo externo suave na cor do estado
        halo_r = s * 0.5
        halo = QRadialGradient(c, halo_r)
        halo.setColorAt(0.0, self._rgba(col, 0))
        halo.setColorAt(0.55, self._rgba(col, 46 if active else 26))
        halo.setColorAt(0.78, self._rgba(col, 62 if self._hover else (34 if active else 18)))
        halo.setColorAt(1.0, self._rgba(col, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(c, halo_r, halo_r)

        # anel externo fixo bem fino
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        p.drawEllipse(c, s * 0.435, s * 0.435)

        # arcos girando
        arc_r = s * 0.425
        rect = QRectF(c.x() - arc_r, c.y() - arc_r, arc_r * 2, arc_r * 2)
        p.setPen(QPen(self._rgba(col, 215), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        a = int(self.angle * 16)
        p.drawArc(rect, a, 70 * 16)
        p.drawArc(rect, a + 180 * 16, 70 * 16)
        inner_r = s * 0.385
        rect2 = QRectF(c.x() - inner_r, c.y() - inner_r, inner_r * 2, inner_r * 2)
        p.setPen(QPen(QColor(255, 255, 255, 48), 1.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        b = -int(self.angle * 0.7 * 16)
        p.drawArc(rect2, b, 46 * 16)
        p.drawArc(rect2, b + 180 * 16, 46 * 16)

        # corpo de vidro escuro
        body_r = s * 0.335
        body = QRadialGradient(QPointF(c.x() - body_r * 0.35, c.y() - body_r * 0.4), body_r * 1.9)
        body.setColorAt(0.0, QColor(54, 58, 74, 245))
        body.setColorAt(0.55, QColor(24, 26, 36, 245))
        body.setColorAt(1.0, QColor(9, 10, 16, 250))
        p.setBrush(body)
        p.setPen(QPen(QColor(255, 255, 255, 36), 1.1))
        p.drawEllipse(c, body_r, body_r)

        # reflexo sutil no topo do vidro
        hi = QRadialGradient(QPointF(c.x() - body_r * 0.32, c.y() - body_r * 0.42), body_r * 0.9)
        hi.setColorAt(0.0, QColor(255, 255, 255, 70))
        hi.setColorAt(0.5, QColor(255, 255, 255, 12))
        hi.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(hi)
        p.drawEllipse(c, body_r - 1.5, body_r - 1.5)

        # nucleo luminoso pulsante
        amp = 0.07 if self.mode in ("speaking", "listening") else 0.035
        core_r = s * 0.145 * (1.0 + amp * breathe)
        light = (min(255.0, col[0] + 40), min(255.0, col[1] + 40), min(255.0, col[2] + 40))
        dark = (col[0] * 0.35, col[1] * 0.35, col[2] * 0.35)
        core = QRadialGradient(QPointF(c.x() - core_r * 0.3, c.y() - core_r * 0.35), core_r * 2.1)
        core.setColorAt(0.0, QColor(255, 255, 255, 235))
        core.setColorAt(0.32, self._rgba(light, 245))
        core.setColorAt(0.75, self._rgba(col, 235))
        core.setColorAt(1.0, self._rgba(dark, 230))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(core)
        p.drawEllipse(c, core_r, core_r)

    # interacao: clique fala, arrastar move
    def enterEvent(self, _ev) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, _ev) -> None:
        self._hover = False
        self.update()

    def contextMenuEvent(self, ev) -> None:
        if self.menu is not None:
            self.menu.exec(ev.globalPos())

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self._press_global = ev.globalPosition()
            self._drag_offset = ev.globalPosition() - QPointF(self.frameGeometry().topLeft())
            self._dragged = False

    def mouseMoveEvent(self, ev) -> None:
        if self._drag_offset is None or self._press_global is None:
            return
        delta = ev.globalPosition() - self._press_global
        if not self._dragged and (abs(delta.x()) + abs(delta.y())) > 6:
            self._dragged = True
        if self._dragged:
            self.move((ev.globalPosition() - self._drag_offset).toPoint())
            self.caption.follow(self)

    def mouseReleaseEvent(self, ev) -> None:
        was_drag = self._dragged
        self._drag_offset = None
        self._press_global = None
        self._dragged = False
        if ev.button() == Qt.MouseButton.LeftButton and not was_drag:
            self.bridge.listen_requested.emit()


class Caption(QWidget):
    """Legenda em pilula escura sob a orbe; some sozinha alguns segundos depois."""

    W, H = 520, 88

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
        self.label.setGeometry(22, 10, self.W - 44, self.H - 20)
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setFont(QFont("Segoe UI", 10))
        self.label.setStyleSheet("color: #f3f5fa; background: transparent;")
        bridge.caption.connect(self.show_text)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.W - 1, self.H - 1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(10, 12, 18, 238))
        p.drawRoundedRect(rect, 20, 20)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.drawRoundedRect(rect, 20, 20)

    def show_text(self, text: str) -> None:
        self.label.setText(text[:240])
        self.show()
        self.raise_()
        self._hide_timer.start(10000)

    def follow(self, orb: Orb) -> None:
        g = orb.frameGeometry()
        x = max(8, min(g.center().x() - self.W // 2, QApplication.primaryScreen().availableGeometry().right() - self.W - 8))
        y = min(g.bottom() + 4, QApplication.primaryScreen().availableGeometry().bottom() - self.H - 8)
        self.move(x, y)


def tray_icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QPointF(32, 32)
    accent = QColor(232, 72, 84)
    halo = QRadialGradient(c, 31)
    halo.setColorAt(0.0, accent)
    halo.setColorAt(0.65, accent)
    halo.setColorAt(1.0, QColor(232, 72, 84, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(halo)
    p.drawEllipse(c, 31, 31)
    body = QRadialGradient(QPointF(24, 22), 36)
    body.setColorAt(0.0, QColor(62, 66, 84))
    body.setColorAt(0.55, QColor(24, 26, 36))
    body.setColorAt(1.0, QColor(9, 10, 16))
    p.setBrush(body)
    p.drawEllipse(c, 22, 22)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 40), 1.5))
    p.drawEllipse(c, 27, 27)
    p.setPen(QPen(accent, 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawArc(QRectF(5, 5, 54, 54), 30 * 16, 80 * 16)
    p.drawArc(QRectF(5, 5, 54, 54), 210 * 16, 80 * 16)
    core = QRadialGradient(QPointF(30, 29), 14)
    core.setColorAt(0.0, QColor(255, 235, 233))
    core.setColorAt(0.45, QColor(245, 96, 104))
    core.setColorAt(1.0, QColor(110, 20, 28))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(core)
    p.drawEllipse(c, 8.5, 8.5)
    p.end()
    return QIcon(pix)


def _safe_say(text: str) -> None:
    try:
        voice.speak(text)
    except Exception as exc:  # noqa: BLE001
        log.warning("Falha ao falar: %s", exc)


def main() -> None:
    scheduler.start_scheduler()
    threading.Thread(target=voice.prewarm, name="sexta-prewarm", daemon=True).start()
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

    def on_listen_request() -> None:
        if loop is not None:
            loop.force.set()
        else:
            bridge.caption.emit(
                "Microfone indisponivel, senhor. Use 'Digitar comando...' ou o painel web."
            )

    bridge.listen_requested.connect(on_listen_request)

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

    def open_settings() -> None:
        from . import settings_ui

        def saved(_result: dict) -> None:
            bridge.caption.emit("Configurações salvas e aplicadas, senhor.")

        try:
            settings_ui.open_settings(parent=None, on_saved=saved)
        except Exception as exc:  # noqa: BLE001
            log.exception("Erro ao abrir configuracoes")
            QMessageBox.warning(None, "Configurações", f"Não foi possível abrir: {exc}")

    tray = QSystemTrayIcon(tray_icon())
    menu = QMenu()
    act_listen = QAction("Ouvir agora (sem dizer 'Sexta')")
    act_listen.setEnabled(loop is not None)
    if loop is not None:
        act_listen.triggered.connect(loop.force.set)
    act_text = QAction("Digitar comando...")
    act_text.triggered.connect(ask_text)
    act_settings = QAction("Configurações...")
    act_settings.triggered.connect(open_settings)
    act_panel = QAction("Abrir painel web")
    act_panel.triggered.connect(lambda: webbrowser.open(panel_url))
    act_quit = QAction("Sair")
    act_quit.triggered.connect(app.quit)
    menu.addAction(act_listen)
    menu.addAction(act_text)
    menu.addSeparator()
    menu.addAction(act_settings)
    menu.addAction(act_panel)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.setToolTip("Sexta-Feira — clique para falar")
    tray.show()
    orb.menu = menu

    app.exec()
    if loop is not None:
        loop.stop.set()


if __name__ == "__main__":
    main()
