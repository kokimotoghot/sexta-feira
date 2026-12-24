"""Autostart: inicia a Sexta-Feira (orbe + painel + voz) junto com o sistema.

Windows: chave HKCU\\...\\Run (nao precisa de administrador).
Linux: arquivo ~/.config/autostart/sexta-feira.desktop.
"""

from __future__ import annotations

import os
import platform
import shutil
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "SextaFeira"
LINUX_DESKTOP = Path.home() / ".config" / "autostart" / "sexta-feira.desktop"


def desktop_command() -> str:
    """Comando que abre o app de desktop (orbe + bandeja + voz + painel)."""
    exe = shutil.which("sexta-desktop")
    if exe:
        return f'"{exe}"'
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    runner = pyw if pyw.exists() else py
    return f'"{runner}" -m sexta.desktop'


def _windows_enable(command: str) -> None:
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command)


def _windows_disable() -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE_NAME)
    except FileNotFoundError:
        pass


def _windows_status() -> tuple[bool, str]:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
            return True, str(value)
    except FileNotFoundError:
        return False, ""


def enable() -> str:
    command = desktop_command()
    system = platform.system()
    if system == "Windows":
        _windows_enable(command)
        return f"Autostart ligado: a Sexta-Feira (desktop) abre junto com o Windows.\nComando: {command}"
    if system == "Linux":
        LINUX_DESKTOP.parent.mkdir(parents=True, exist_ok=True)
        LINUX_DESKTOP.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Sexta-Feira\n"
            "Comment=Assistente pessoal de IA\n"
            f"Exec={command.replace('\"', '')}\n"
            "Terminal=false\n"
            "X-GNOME-Autostart-enabled=true\n",
            encoding="utf-8",
        )
        return f"Autostart ligado: {LINUX_DESKTOP}\nComando: {command}"
    return f"Autostart nao suportado automaticamente em {system}. Crie um atalho manual para: {command}"


def disable() -> str:
    system = platform.system()
    if system == "Windows":
        _windows_disable()
        return "Autostart desligado."
    if system == "Linux":
        try:
            LINUX_DESKTOP.unlink()
        except FileNotFoundError:
            pass
        return "Autostart desligado."
    return f"Autostart nao suportado automaticamente em {system}."


def is_enabled() -> bool:
    system = platform.system()
    if system == "Windows":
        return _windows_status()[0]
    if system == "Linux":
        return LINUX_DESKTOP.exists()
    return False


def status_text() -> str:
    system = platform.system()
    if system == "Windows":
        enabled, value = _windows_status()
    elif system == "Linux":
        enabled = LINUX_DESKTOP.exists()
        value = str(LINUX_DESKTOP) if enabled else ""
    else:
        return f"Autostart nao suportado automaticamente em {system}."
    if enabled:
        return f"Autostart ligado.\nComando: {value}"
    return f"Autostart desligado.\nPara ligar: sexta autostart on\nComando que seria usado: {desktop_command()}"
