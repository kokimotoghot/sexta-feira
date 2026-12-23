"""Ferramentas reais da Sexta-Feira: terminal, arquivos, web, documentos, tela,
area de transferencia, notificacoes, lembretes e memoria.

Cada ferramenta tem nome, descricao, esquema JSON dos parametros e uma funcao.
O modelo so pede; quem executa (e valida) e este modulo, no PC do usuario.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from . import config, integrations, memory, notify

HOME = Path.home()
_DANGER = re.compile(
    r"(format\s+[a-z]:|rm\s+-[a-z]*r[a-z]*\s+/|remove-item.*-recurse.*[a-z]:\\?\s*$|"
    r"del\s+/[sq].*[a-z]:\\|rd\s+/s\s+[a-z]:\\|shutdown|restart-computer|"
    r"stop-computer|diskpart|cipher\s+/w|bcdedit|reg\s+delete)",
    re.I,
)
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ------------------------------------------------------------------ helpers
def _safe_path(p: str) -> Path:
    path = Path(p).expanduser()
    return path if path.is_absolute() else HOME / path


def _ps(script: str, timeout: int = 60) -> tuple[int, str, str]:
    """Roda um script no PowerShell (Windows)."""
    if platform.system() != "Windows":
        return 1, "", "recurso exclusivo do Windows"
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
        creationflags=_CREATE_NO_WINDOW,
    )
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _extra_missing(feature: str, package: str) -> str:
    return (
        f"Recurso '{feature}' nao instalado ({package}). "
        "Instale a versao completa: uv tool install --force \"sexta-feira[full] @ "
        "git+https://github.com/kokimotoghot/sexta-feira.git\""
    )


# ------------------------------------------------------------------ terminal / arquivos
def run_shell(command: str) -> str:
    if _DANGER.search(command) and not config.ALLOW_DANGEROUS:
        return (
            "RECUSADO: comando potencialmente destrutivo. Peça ao usuario para executar "
            "manualmente e confirmar (ou ativar SEXTA_ALLOW_DANGEROUS=1)."
        )
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=120,
            encoding="utf-8",
            errors="replace",
            creationflags=_CREATE_NO_WINDOW,
        )
        out = (r.stdout or "") + (("\n[erro]\n" + r.stderr) if r.stderr else "")
        return out.strip()[:6000] or f"(sem saida, codigo {r.returncode})"
    except subprocess.TimeoutExpired:
        return "ERRO: o comando passou de 120 s e foi interrompido."
    except OSError as exc:
        return f"ERRO ao rodar comando: {exc}"


def read_file(path: str, max_chars: int = 8000) -> str:
    p = _safe_path(path)
    try:
        return p.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except OSError as exc:
        return f"ERRO ao ler: {exc}"


def write_file(path: str, content: str) -> str:
    p = _safe_path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Arquivo gravado: {p}"
    except OSError as exc:
        return f"ERRO ao gravar: {exc}"


def append_file(path: str, content: str) -> str:
    p = _safe_path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(content)
        return f"Conteudo adicionado em: {p}"
    except OSError as exc:
        return f"ERRO ao adicionar: {exc}"


def list_dir(path: str = ".") -> str:
    p = _safe_path(path)
    try:
        items = sorted(p.iterdir(), key=lambda i: (not i.is_dir(), i.name.lower()))[:80]
        return "\n".join(f"{'[dir] ' if i.is_dir() else '      '}{i.name}" for i in items) or "(vazio)"
    except OSError as exc:
        return f"ERRO ao listar: {exc}"


def delete_path(path: str) -> str:
    if not config.ALLOW_DANGEROUS:
        return (
            "RECUSADO: apagar arquivos/pastas exige confirmacao do usuario. "
            "Ative SEXTA_ALLOW_DANGEROUS=1 se tiver certeza."
        )
    p = _safe_path(path).resolve()
    home = HOME.resolve()
    if p == home or p == Path(p.anchor):
        return "RECUSADO: nao apago a raiz do disco nem a pasta do usuario."
    try:
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
        else:
            return f"Nao existe: {p}"
        return f"Removido: {p}"
    except OSError as exc:
        return f"ERRO ao remover: {exc}"


def open_app(target: str) -> str:
    """Abre programa, arquivo, pasta ou URL no PC."""
    try:
        if platform.system() == "Windows":
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", f"Start-Process {_ps_quote(target)}"],
                creationflags=_CREATE_NO_WINDOW,
            )
        else:
            webbrowser.open(target) if "://" in target else subprocess.Popen([target])
        return f"Abrindo: {target}"
    except OSError as exc:
        return f"ERRO ao abrir: {exc}"


def open_url(url: str) -> str:
    try:
        webbrowser.open(url)
        return f"Abrindo no navegador: {url}"
    except Exception as exc:  # noqa: BLE001
        return f"ERRO ao abrir URL: {exc}"


# ------------------------------------------------------------------ web
def web_search(query: str) -> str:
    try:
        from ddgs import DDGS

        hits = list(DDGS().text(query, max_results=6))
        if not hits:
            return "(sem resultados)"
        return "\n\n".join(
            f"{h.get('title')}\n{h.get('href')}\n{h.get('body')}" for h in hits
        )[:8000]
    except Exception as exc:  # noqa: BLE001
        return f"ERRO na busca: {exc}"


def fetch_url(url: str, max_chars: int = 8000) -> str:
    try:
        r = httpx.get(url, timeout=30, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
        html = r.text
        html = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", html)
        text = re.sub(r"(?s)<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text)
        return text.strip()[:max_chars] or "(pagina sem texto)"
    except httpx.HTTPError as exc:
        return f"ERRO ao buscar URL: {exc}"


def browse(url: str, max_chars: int = 8000) -> str:
    """Abre uma pagina em navegador real (Playwright) e devolve o texto renderizado."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return _extra_missing("navegador", "playwright")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"
            )
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1500)
            text = page.inner_text("body")
            browser.close()
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        return text[:max_chars] or "(pagina sem texto)"
    except Exception as exc:  # noqa: BLE001
        return (
            f"ERRO no navegador: {exc}. "
            "Se faltar o Chromium, rode: sexta browser-install"
        )


# ------------------------------------------------------------------ documentos
def read_document(path: str, max_chars: int = 8000) -> str:
    p = _safe_path(path)
    if not p.exists():
        return f"ERRO: arquivo nao encontrado: {p}"
    suffix = p.suffix.lower()
    try:
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return _extra_missing("PDF", "pypdf")
            reader = PdfReader(str(p))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
            return text[:max_chars] or "(PDF sem texto extraivel)"
        if suffix == ".docx":
            try:
                import docx
            except ImportError:
                return _extra_missing("Word", "python-docx")
            doc = docx.Document(str(p))
            text = "\n".join(par.text for par in doc.paragraphs if par.text.strip())
            return text[:max_chars] or "(documento vazio)"
        if suffix in (".xlsx", ".xlsm"):
            try:
                import openpyxl
            except ImportError:
                return _extra_missing("Excel", "openpyxl")
            wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
            parts = []
            for ws in wb.worksheets:
                parts.append(f"### Planilha: {ws.title}")
                for row in ws.iter_rows(values_only=True):
                    if any(c is not None for c in row):
                        parts.append(" | ".join("" if c is None else str(c) for c in row))
            return "\n".join(parts)[:max_chars]
        return read_file(path, max_chars)
    except Exception as exc:  # noqa: BLE001
        return f"ERRO ao ler documento: {exc}"


# ------------------------------------------------------------------ sistema
def get_system_info() -> str:
    lines = [
        f"Sistema: {platform.system()} {platform.release()} ({platform.version()})",
        f"Maquina: {platform.node()} / usuario {os.environ.get('USERNAME') or os.environ.get('USER') or '?'}",
        f"Python: {platform.python_version()} / CPU: {os.cpu_count()} nucleos",
    ]
    try:
        usage = shutil.disk_usage(str(HOME))
        lines.append(
            f"Disco (home): {usage.free / 1e9:.1f} GB livres de {usage.total / 1e9:.1f} GB"
        )
    except OSError:
        pass
    if platform.system() == "Windows":
        code, out, _ = _ps(
            "$os = Get-CimInstance Win32_OperatingSystem; "
            "$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average; "
            "\"RAM: {0:N1} GB livres de {1:N1} GB\" -f ($os.FreePhysicalMemory/1MB), ($os.TotalVisibleMemorySize/1MB); "
            "\"CPU: {0:N0}%\" -f $cpu",
            timeout=20,
        )
        if code == 0 and out:
            lines.append(out)
    return "\n".join(lines)


def get_clipboard() -> str:
    if platform.system() != "Windows":
        return "ERRO: area de transferencia suportada apenas no Windows."
    code, out, err = _ps("Get-Clipboard -Raw", timeout=15)
    return out if code == 0 else f"ERRO: {err}"


def set_clipboard(text: str) -> str:
    if platform.system() != "Windows":
        return "ERRO: area de transferencia suportada apenas no Windows."
    code, _, err = _ps(f"Set-Clipboard -Value {_ps_quote(text)}", timeout=15)
    return "Copiado para a area de transferencia." if code == 0 else f"ERRO: {err}"


def take_screenshot(path: str = "") -> str:
    """Captura a tela principal e salva em PNG. Devolve o caminho do arquivo."""
    if platform.system() != "Windows":
        return "ERRO: captura de tela via PowerShell suportada apenas no Windows."
    out_dir = config.DATA / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = _safe_path(path) if path else out_dir / f"tela_{datetime.now():%Y%m%d_%H%M%S}.png"
    dest.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "
        "$bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; "
        "$g=[System.Drawing.Graphics]::FromImage($bmp); "
        "$g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); "
        f"$bmp.Save({_ps_quote(str(dest))},[System.Drawing.Imaging.ImageFormat]::Png); "
        "Write-Output \"$($b.Width)x$($b.Height)\""
    )
    code, out, err = _ps(script, timeout=30)
    if code != 0:
        return f"ERRO ao capturar tela: {err[:300]}"
    return f"Captura salva em {dest} ({out})"


def ui_click(x: int, y: int) -> str:
    try:
        import pyautogui
    except ImportError:
        return _extra_missing("controle de mouse/teclado", "pyautogui")
    pyautogui.click(int(x), int(y))
    return f"Clique em ({x}, {y})."


def ui_type(text: str) -> str:
    try:
        import pyautogui
    except ImportError:
        return _extra_missing("controle de mouse/teclado", "pyautogui")
    pyautogui.write(text, interval=0.02)
    return f"Texto digitado ({len(text)} caracteres)."


def ui_hotkey(keys: str) -> str:
    """Ex.: 'ctrl+s', 'alt+tab', 'win+r'."""
    try:
        import pyautogui
    except ImportError:
        return _extra_missing("controle de mouse/teclado", "pyautogui")
    combo = [k.strip().lower() for k in keys.split("+") if k.strip()]
    if not combo:
        return "ERRO: informe as teclas, ex.: ctrl+s"
    pyautogui.hotkey(*combo)
    return f"Atalho executado: {'+'.join(combo)}"


# ------------------------------------------------------------------ memoria
def remember(text: str, layer: str = "fato", tags: str = "") -> str:
    return memory.remember(text, layer=layer, tags=tags)


def recall(query: str = "", layer: str = "") -> str:
    return memory.recall(query=query, layer=layer)


# ------------------------------------------------------------------ lembretes
def parse_when(when: str) -> datetime:
    """Aceita '10m', '1h30m', '2d', '90' (minutos), 'HH:MM' ou data ISO/BR."""
    raw = when.strip().lower()
    now = datetime.now()
    rel = re.fullmatch(r"(?:(\d+)\s*d)?\s*(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s)?", raw)
    if rel and any(rel.groups()):
        d, h, m, s = (int(x or 0) for x in rel.groups())
        return now + timedelta(days=d, hours=h, minutes=m, seconds=s)
    if re.fullmatch(r"\d+(?:[.,]\d+)?", raw):
        return now + timedelta(minutes=float(raw.replace(",", ".")))
    try:
        parsed = datetime.strptime(f"{now.year} {when.strip()}", "%Y %d/%m %H:%M")
        return parsed if parsed >= now else parsed.replace(year=now.year + 1)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(when.strip(), fmt)
        except ValueError:
            continue
    try:
        hh, mm = when.strip().split(":")
        target = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
        return target if target > now else target + timedelta(days=1)
    except Exception:  # noqa: BLE001
        raise ValueError(
            "Formato de horario invalido. Use '10m', '1h30m', '2d', 'HH:MM' ou 'AAAA-MM-DD HH:MM'."
        ) from None


def set_reminder(text: str, when: str) -> str:
    try:
        due = parse_when(when)
    except ValueError as exc:
        return f"ERRO: {exc}"
    rid = memory.add_reminder(text, due.timestamp())
    formatted = due.strftime("%d/%m/%Y as %H:%M")
    return f"Lembrete #{rid} agendado para {formatted}: {text}"


def list_reminders() -> str:
    rows = memory.list_reminders()
    if not rows:
        return "(nenhum lembrete pendente)"
    return "\n".join(
        f"#{r['id']} - {datetime.fromtimestamp(r['due']):%d/%m/%Y %H:%M} - {r['text']}"
        for r in rows
    )


def cancel_reminder(id: int) -> str:
    return f"Lembrete #{id} cancelado." if memory.cancel_reminder(int(id)) else f"Lembrete #{id} nao encontrado."


# ------------------------------------------------------------------ registro
TOOLS: dict[str, dict[str, Any]] = {
    "run_shell": {
        "fn": run_shell,
        "desc": "Roda um comando no PowerShell do PC do usuario. Use para automacao real.",
        "params": {"command": {"type": "string", "description": "Comando PowerShell"}},
        "required": ["command"],
    },
    "read_file": {
        "fn": read_file,
        "desc": "Le um arquivo de texto do PC.",
        "params": {"path": {"type": "string", "description": "Caminho do arquivo"}},
        "required": ["path"],
    },
    "write_file": {
        "fn": write_file,
        "desc": "Cria ou substitui um arquivo de texto no PC.",
        "params": {
            "path": {"type": "string", "description": "Caminho do arquivo"},
            "content": {"type": "string", "description": "Conteudo completo"},
        },
        "required": ["path", "content"],
    },
    "append_file": {
        "fn": append_file,
        "desc": "Adiciona texto ao final de um arquivo (sem apagar o conteudo).",
        "params": {
            "path": {"type": "string", "description": "Caminho do arquivo"},
            "content": {"type": "string", "description": "Texto a adicionar"},
        },
        "required": ["path", "content"],
    },
    "list_dir": {
        "fn": list_dir,
        "desc": "Lista o conteudo de uma pasta.",
        "params": {"path": {"type": "string", "description": "Pasta (padrao: home do usuario)"}},
        "required": [],
    },
    "delete_path": {
        "fn": delete_path,
        "desc": "Apaga arquivo ou pasta (so funciona com SEXTA_ALLOW_DANGEROUS=1).",
        "params": {"path": {"type": "string", "description": "Caminho a apagar"}},
        "required": ["path"],
    },
    "open_app": {
        "fn": open_app,
        "desc": "Abre um programa, arquivo, pasta ou site no PC (ex.: notepad, chrome, https://...).",
        "params": {"target": {"type": "string", "description": "Programa, caminho ou URL"}},
        "required": ["target"],
    },
    "open_url": {
        "fn": open_url,
        "desc": "Abre uma URL no navegador padrao do usuario.",
        "params": {"url": {"type": "string", "description": "URL completa (https://...)"}},
        "required": ["url"],
    },
    "web_search": {
        "fn": web_search,
        "desc": "Pesquisa na web (DuckDuckGo) e devolve titulos, links e resumos.",
        "params": {"query": {"type": "string", "description": "O que pesquisar"}},
        "required": ["query"],
    },
    "fetch_url": {
        "fn": fetch_url,
        "desc": "Baixa uma pagina da web e devolve o texto.",
        "params": {"url": {"type": "string", "description": "URL completa"}},
        "required": ["url"],
    },
    "browse": {
        "fn": browse,
        "desc": "Abre uma pagina em navegador real (JavaScript) e devolve o texto renderizado.",
        "params": {"url": {"type": "string", "description": "URL completa"}},
        "required": ["url"],
    },
    "read_document": {
        "fn": read_document,
        "desc": "Le PDF, Word (.docx), Excel (.xlsx) ou texto e devolve o conteudo.",
        "params": {"path": {"type": "string", "description": "Caminho do documento"}},
        "required": ["path"],
    },
    "get_system_info": {
        "fn": get_system_info,
        "desc": "Informa sistema, CPU, RAM e disco deste computador.",
        "params": {},
        "required": [],
    },
    "get_clipboard": {
        "fn": get_clipboard,
        "desc": "Le o texto da area de transferencia.",
        "params": {},
        "required": [],
    },
    "set_clipboard": {
        "fn": set_clipboard,
        "desc": "Copia um texto para a area de transferencia.",
        "params": {"text": {"type": "string", "description": "Texto a copiar"}},
        "required": ["text"],
    },
    "take_screenshot": {
        "fn": take_screenshot,
        "desc": "Captura a tela atual e salva em PNG; devolve o caminho do arquivo.",
        "params": {"path": {"type": "string", "description": "Caminho opcional do PNG"}},
        "required": [],
    },
    "ui_click": {
        "fn": ui_click,
        "desc": "Clica com o mouse na posicao (x, y) da tela (requer extra full).",
        "params": {
            "x": {"type": "integer", "description": "Coordenada X"},
            "y": {"type": "integer", "description": "Coordenada Y"},
        },
        "required": ["x", "y"],
    },
    "ui_type": {
        "fn": ui_type,
        "desc": "Digita um texto via teclado na janela ativa (requer extra full).",
        "params": {"text": {"type": "string", "description": "Texto a digitar"}},
        "required": ["text"],
    },
    "ui_hotkey": {
        "fn": ui_hotkey,
        "desc": "Executa um atalho de teclado, ex.: ctrl+s, alt+tab, win+r (requer extra full).",
        "params": {"keys": {"type": "string", "description": "Teclas separadas por +"}},
        "required": ["keys"],
    },
    "remember": {
        "fn": remember,
        "desc": "Guarda um fato na memoria de longo prazo. layer: fato | perfil | preferencia | projeto.",
        "params": {
            "text": {"type": "string", "description": "O fato a lembrar"},
            "layer": {"type": "string", "description": "Camada: fato, perfil, preferencia ou projeto"},
            "tags": {"type": "string", "description": "Palavras-chave separadas por virgula"},
        },
        "required": ["text"],
    },
    "recall": {
        "fn": recall,
        "desc": "Busca fatos na memoria de longo prazo.",
        "params": {
            "query": {"type": "string", "description": "Palavra-chave (vazio = tudo)"},
            "layer": {"type": "string", "description": "Filtrar por camada (opcional)"},
        },
        "required": [],
    },
    "set_reminder": {
        "fn": set_reminder,
        "desc": "Agenda um lembrete que sera avisado na hora marcada (toast + webhook).",
        "params": {
            "text": {"type": "string", "description": "O que lembrar"},
            "when": {"type": "string", "description": "Quando: '10m', '1h30m', '2d', 'HH:MM' ou 'AAAA-MM-DD HH:MM'"},
        },
        "required": ["text", "when"],
    },
    "list_reminders": {
        "fn": list_reminders,
        "desc": "Lista os lembretes pendentes.",
        "params": {},
        "required": [],
    },
    "cancel_reminder": {
        "fn": cancel_reminder,
        "desc": "Cancela um lembrete pelo numero (id).",
        "params": {"id": {"type": "integer", "description": "Numero do lembrete"}},
        "required": ["id"],
    },
    "notify": {
        "fn": notify.notify,
        "desc": "Avisa o usuario agora: toast na tela e canais configurados (ntfy no celular, Discord, webhook).",
        "params": {
            "title": {"type": "string", "description": "Titulo curto"},
            "message": {"type": "string", "description": "Mensagem do aviso"},
        },
        "required": ["message"],
    },
    "get_weather": {
        "fn": integrations.get_weather,
        "desc": "Clima atual e previsao (ate 7 dias) usando Open-Meteo (gratis, sem chave).",
        "params": {
            "city": {"type": "string", "description": "Cidade (opcional; padrao: SEXTA_CITY ou localizacao por IP)"},
            "days": {"type": "integer", "description": "Dias de previsao (1 a 7, padrao 3)"},
        },
        "required": [],
    },
    "calendar_agenda": {
        "fn": integrations.calendar_agenda,
        "desc": "Lista os proximos compromissos das agendas .ics configuradas (Google Agenda etc.).",
        "params": {
            "days": {"type": "integer", "description": "Quantos dias a frente olhar (padrao 7)"},
        },
        "required": [],
    },
    "save_note": {
        "fn": integrations.save_note,
        "desc": "Salva uma nota em markdown na pasta de notas (pode ser um cofre Obsidian).",
        "params": {
            "title": {"type": "string", "description": "Titulo/nome do arquivo da nota"},
            "content": {"type": "string", "description": "Conteudo da nota"},
            "append": {"type": "boolean", "description": "true para acrescentar a uma nota existente"},
        },
        "required": ["title", "content"],
    },
    "list_notes": {
        "fn": integrations.list_notes,
        "desc": "Lista as notas salvas na pasta de notas.",
        "params": {},
        "required": [],
    },
    "home_status": {
        "fn": integrations.home_status,
        "desc": "Consulta o Home Assistant: sem argumento resume luzes/tomadas/climas; com entity_id mostra o estado.",
        "params": {
            "entity_id": {"type": "string", "description": "Entidade opcional, ex.: light.sala"},
        },
        "required": [],
    },
    "home_control": {
        "fn": integrations.home_control,
        "desc": "Controla uma entidade do Home Assistant (ligar, desligar ou alternar).",
        "params": {
            "entity_id": {"type": "string", "description": "Entidade, ex.: light.sala"},
            "action": {"type": "string", "description": "turn_on, turn_off ou toggle"},
        },
        "required": ["entity_id", "action"],
    },
}


def schemas(names: list[str] | None = None) -> list[dict]:
    """Esquemas no formato da API para as ferramentas permitidas."""
    out = []
    for name in names if names is not None else list(TOOLS):
        if name not in TOOLS:
            continue
        t = TOOLS[name]
        out.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": t["desc"],
                    "parameters": {
                        "type": "object",
                        "properties": t["params"],
                        "required": t["required"],
                    },
                },
            }
        )
    return out


def run(name: str, args: dict) -> str:
    t = TOOLS.get(name)
    if not t:
        return f"ERRO: ferramenta desconhecida '{name}'"
    try:
        return str(t["fn"](**(args or {})))
    except TypeError as exc:
        return f"ERRO: argumentos invalidos para {name}: {exc}"
    except Exception as exc:  # noqa: BLE001
        return f"ERRO na ferramenta {name}: {exc}"
