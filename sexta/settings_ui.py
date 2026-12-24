"""Janela de Configuracoes do desktop (PyQt6), aberta pela bandeja ou botao direito no orbe.

Le o schema de `sexta.settings` (mesmo usado pelo painel web), monta uma aba
por grupo, salva no .env e aplica na hora. Segredos aparecem mascarados.
"""

from __future__ import annotations

import threading
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import notify, settings, voice
from .log import get_logger

log = get_logger("sexta.settings_ui")

_DARK = """
QDialog { background: #12131a; color: #ececf1; }
QLabel { color: #ececf1; }
QLabel#title { font-size: 19px; font-weight: 600; color: #ffb3ad; }
QLabel#subtitle, QLabel#help { color: #8a8a99; font-size: 11px; }
QLabel#fieldLabel { font-weight: 600; }
QLabel#status { color: #9fd3ff; font-size: 12px; }
QTabWidget::pane { border: 1px solid #262633; border-radius: 10px; top: -1px; background: #15161f; }
QTabBar::tab { background: #1b1c27; color: #9a9aa8; padding: 8px 14px; margin-right: 4px;
               border-top-left-radius: 8px; border-top-right-radius: 8px; }
QTabBar::tab:selected { background: #262838; color: #ffffff; }
QLineEdit, QComboBox, QSpinBox { background: #0f1017; border: 1px solid #2e2e3a; border-radius: 7px;
               padding: 6px 8px; color: #ececf1; selection-background-color: #ff3b30; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #ff5f55; }
QLineEdit:disabled { color: #6c6c7a; }
QComboBox QAbstractItemView { background: #15161f; color: #ececf1; selection-background-color: #ff3b30; }
QCheckBox { color: #ececf1; spacing: 6px; }
QPushButton { background: #2a2a35; color: #ececf1; border: 0; border-radius: 8px; padding: 8px 14px; }
QPushButton:hover { background: #353542; }
QPushButton#primary { background: #e5484d; color: #ffffff; font-weight: 600; }
QPushButton#primary:hover { background: #ff5f55; }
QScrollArea { border: 0; background: transparent; }
QWidget#page { background: #15161f; }
"""


class SettingsDialog(QDialog):
    bg_done = pyqtSignal(str)

    def __init__(self, payload: dict[str, Any], on_saved=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Configurações — Sexta-Feira")
        self.setModal(True)
        self.resize(640, 640)
        self.setMinimumSize(520, 520)
        self.setStyleSheet(_DARK)
        self.payload = payload
        self.on_saved = on_saved
        self.widgets: dict[str, dict[str, Any]] = {}
        self.bg_done.connect(self._set_status)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(8)

        title = QLabel("Configurações da Sexta-Feira")
        title.setObjectName("title")
        root.addWidget(title)
        subtitle = QLabel("As alterações são salvas no arquivo de configuração e aplicadas na hora.")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        tabs = QTabWidget()
        for group in payload.get("groups", []):
            tabs.addTab(self._build_page(group), group["title"])
        root.addWidget(tabs, 1)

        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(18)
        root.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.btn_test_voice = QPushButton("Testar voz no computador")
        self.btn_test_voice.clicked.connect(self._test_voice)
        self.btn_test_notify = QPushButton("Testar notificações")
        self.btn_test_notify.clicked.connect(self._test_notify)
        buttons.addWidget(self.btn_test_voice)
        buttons.addWidget(self.btn_test_notify)
        buttons.addStretch(1)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Salvar")
        btn_save.setObjectName("primary")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._save)
        buttons.addWidget(btn_cancel)
        buttons.addWidget(btn_save)
        root.addLayout(buttons)

    # ------------------------------------------------------------------ UI
    def _build_page(self, group: dict[str, Any]) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(14)
        for field in group.get("fields", []):
            self._add_field(layout, field)
        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _add_field(self, layout: QVBoxLayout, field: dict[str, Any]) -> None:
        key = field["key"]
        kind = field["type"]
        entry: dict[str, Any] = {"field": field, "clear": None}
        if key == "SEXTA_AUTOSTART":
            # o valor real vem do registro/atalho de autostart, nao do .env
            kind = "bool"

        if kind == "bool":
            box = QCheckBox(field["label"])
            box.setChecked(bool(field.get("value")))
            entry.update(kind="bool", widget=box)
            layout.addWidget(box)
        else:
            label = QLabel(field["label"])
            label.setObjectName("fieldLabel")
            layout.addWidget(label)
            if kind == "choice":
                combo = QComboBox()
                chosen = ""
                for opt in field.get("options", []):
                    combo.addItem(opt["label"], opt["value"])
                    if str(opt["value"]) == str(field.get("value", "")):
                        chosen = opt["value"]
                idx = combo.findData(chosen)
                if idx < 0:
                    combo.insertItem(0, f"{field.get('value')} (atual)", field.get("value"))
                    combo.setCurrentIndex(0)
                else:
                    combo.setCurrentIndex(idx)
                entry.update(kind="choice", widget=combo)
                layout.addWidget(combo)
            elif kind == "int":
                spin = QSpinBox()
                spin.setRange(1 if key == "SEXTA_PORT" else 0, 65535 if key == "SEXTA_PORT" else 999999)
                try:
                    spin.setValue(int(field.get("value") or field.get("default") or 0))
                except (TypeError, ValueError):
                    spin.setValue(0)
                entry.update(kind="int", widget=spin)
                layout.addWidget(spin)
            elif kind == "secret":
                row = QWidget()
                h = QHBoxLayout(row)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(8)
                line = QLineEdit()
                line.setEchoMode(QLineEdit.EchoMode.Password)
                line.setPlaceholderText(
                    "Configurado — digite para substituir" if field.get("configured") else "Não configurado"
                )
                clear_box = QCheckBox("Limpar")
                clear_box.setVisible(bool(field.get("configured")))
                line.textEdited.connect(lambda _t, cb=clear_box: cb.setChecked(False))
                clear_box.toggled.connect(
                    lambda checked, ln=line: (ln.clear(), ln.setEnabled(not checked))
                )
                h.addWidget(line, 1)
                h.addWidget(clear_box)
                entry.update(kind="secret", widget=line, clear=clear_box)
                layout.addWidget(row)
            else:
                line = QLineEdit(str(field.get("value") or ""))
                entry.update(kind="string", widget=line)
                layout.addWidget(line)

        help_text = field.get("help") or ""
        if field.get("restart"):
            help_text = (help_text + " " if help_text else "") + "(requer reiniciar o desktop/servidor)"
        if help_text:
            help_lbl = QLabel(help_text)
            help_lbl.setObjectName("help")
            help_lbl.setWordWrap(True)
            layout.addWidget(help_lbl)

        self.widgets[key] = entry

    # ------------------------------------------------------------------ acoes
    def _current_choice(self, key: str) -> str:
        entry = self.widgets.get(key)
        if not entry or entry["kind"] != "choice":
            return ""
        data = entry["widget"].currentData()
        return "" if data is None else str(data)

    def _set_status(self, text: str) -> None:
        self.status.setText(text)

    def _run_bg(self, fn) -> None:
        def runner() -> None:
            try:
                msg = fn()
            except Exception as exc:  # noqa: BLE001
                log.warning("Teste de configuracao falhou: %s", exc)
                msg = f"Falhou: {exc}"
            self.bg_done.emit(msg or "")

        threading.Thread(target=runner, name="sexta-settings-test", daemon=True).start()

    def _test_voice(self) -> None:
        device = self._current_choice("SEXTA_OUTPUT_DEVICE")
        self._set_status("Falando uma frase de teste na saída selecionada...")

        def work() -> str:
            voice.speak("Teste de voz da Sexta-Feira, senhor.", device_wanted=device)
            return "Voz de teste reproduzida na saída selecionada."

        self._run_bg(work)

    def _test_notify(self) -> None:
        self._set_status("Enviando notificação de teste...")

        def work() -> str:
            return notify.notify(
                "Teste da Sexta-Feira",
                "Configurações da Sexta-Feira funcionando, senhor.",
                event="settings",
            )

        self._run_bg(work)

    def _collect(self) -> tuple[dict[str, Any], list[str]]:
        values: dict[str, Any] = {}
        clear: list[str] = []
        for key, entry in self.widgets.items():
            kind = entry["kind"]
            widget = entry["widget"]
            if kind == "bool":
                values[key] = bool(widget.isChecked())
            elif kind == "choice":
                data = widget.currentData()
                values[key] = "" if data is None else str(data)
            elif kind == "int":
                values[key] = int(widget.value())
            elif kind == "secret":
                cb = entry.get("clear")
                if cb is not None and cb.isChecked():
                    clear.append(key)
                elif widget.text().strip():
                    values[key] = widget.text().strip()
            else:
                values[key] = widget.text().strip()
        return values, clear

    def _save(self) -> None:
        values, clear = self._collect()
        try:
            result = settings.apply_updates(values, clear)
        except ValueError as exc:
            QMessageBox.warning(self, "Configurações", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            log.exception("Erro ao salvar configuracoes")
            QMessageBox.warning(self, "Configurações", f"Não foi possível salvar: {exc}")
            return
        if self.on_saved is not None:
            try:
                self.on_saved(result)
            except Exception:  # noqa: BLE001
                log.exception("Callback de configuracao falhou")
        if result.get("restart_required"):
            QMessageBox.information(self, "Configurações salvas", result["message"])
        self.accept()


def open_settings(parent=None, on_saved=None) -> dict[str, Any] | None:
    """Abre a janela de configuracoes (modal) e devolve o resultado do salvamento."""
    dialog = SettingsDialog(settings.public_payload(), on_saved=on_saved, parent=parent)
    result = dialog.exec()
    return dialog.payload if result == QDialog.DialogCode.Accepted else None
