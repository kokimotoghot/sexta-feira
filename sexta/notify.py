"""Notificacoes: toast nativo do Windows e webhook para o outro programa do usuario.

O webhook e a saida da ponte: sempre que a Sexta precisa avisar/ordenar algo
a um programa externo, ela faz POST em SEXTA_WEBHOOK_URL com JSON:
    {"source": "sexta-feira", "event": "notify", "ts": 123.45, "title": "...", "message": "..."}
"""

from __future__ import annotations

import os
import platform
import subprocess
import time

import httpx

from . import config, integrations
from .log import get_logger

log = get_logger("sexta.notify")

_TOAST_PS = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$xml = [Windows.Data.Xml.Dom.XmlDocument]::new()
$xml.LoadXml($template.GetXml())
$nodes = $xml.GetElementsByTagName('text')
$nodes.Item(0).AppendChild($xml.CreateTextNode($env:SEXTA_TOAST_TITLE)) > $null
$nodes.Item(1).AppendChild($xml.CreateTextNode($env:SEXTA_TOAST_MSG)) > $null
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
"""


def toast(title: str, message: str) -> bool:
    """Mostra um toast no Windows. Silencioso/best-effort em outros sistemas."""
    if platform.system() != "Windows":
        return False
    env = os.environ.copy()
    env["SEXTA_TOAST_TITLE"] = (title or "Sexta-Feira")[:60]
    env["SEXTA_TOAST_MSG"] = (message or "")[:220]
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _TOAST_PS],
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if r.returncode != 0:
            log.warning("Toast falhou: %s", (r.stderr or "").strip()[:300])
            return False
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Toast falhou: %s", exc)
        return False


def send_webhook(event: str, data: dict) -> bool:
    """POST para SEXTA_WEBHOOK_URL (se configurada). Nunca lanca excecao."""
    url = config.WEBHOOK_URL
    if not url:
        return False
    payload = {"source": "sexta-feira", "event": event, "ts": time.time(), **data}
    try:
        r = httpx.post(
            url,
            json=payload,
            headers={"X-Sexta-Event": event, "Content-Type": "application/json"},
            timeout=8,
        )
        if r.status_code >= 400:
            log.warning("Webhook %s respondeu HTTP %s", url, r.status_code)
            return False
        return True
    except httpx.HTTPError as exc:
        log.warning("Webhook %s falhou: %s", url, exc)
        return False


def notify(title: str, message: str, event: str = "notify") -> str:
    """Avisa o usuario por todos os canais configurados: toast local, webhook,
    ntfy (celular) e Discord."""
    title = title or "Sexta-Feira"
    log.info("NOTIFY [%s] %s: %s", event, title, message)
    showed = toast(title, message)
    hooked = send_webhook(event, {"title": title, "message": message})
    sent_ntfy = integrations.send_ntfy(message, title=title, event=event)
    sent_discord = integrations.send_discord(message, title=title)
    parts = []
    if showed:
        parts.append("toast na tela")
    if hooked:
        parts.append("webhook enviado")
    if sent_ntfy:
        parts.append("ntfy enviado")
    if sent_discord:
        parts.append("Discord enviado")
    if not parts:
        parts.append("registrado no log (sem canais disponiveis)")
    return "Notificacao: " + ", ".join(parts) + "."
