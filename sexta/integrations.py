"""Integracoes gratuitas que rodam junto com a Sexta-Feira.

Nenhuma delas exige chave paga; todas sao opcionais e ligadas por variaveis do .env:
- ntfy.sh        push no celular (so escolher um topico secreto)
- Discord        webhook de canal (URL do webhook)
- Open-Meteo     clima e previsao (sem chave; cidade opcional)
- Calendario     qualquer agenda .ics (Google Agenda, Outlook, Nextcloud...)
- Home Assistant casa inteligente open source (URL + token local)
- Notas          markdown em pasta local (opcionalmente cofre Obsidian)
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from . import config
from .log import get_logger

log = get_logger("sexta.integracoes")

# ------------------------------------------------------------------ ntfy / Discord
def send_ntfy(
    message: str,
    title: str = "Sexta-Feira",
    event: str = "notify",
    topic: str = "",
) -> bool:
    """Envia notificacao push gratuita via ntfy.sh. Nunca lanca excecao."""
    topic = (topic or config.NTFY_TOPIC).strip().strip("/")
    if not topic:
        return False
    payload: dict[str, Any] = {
        "topic": topic,
        "message": (message or "")[:4000],
        "title": (title or "Sexta-Feira")[:120],
    }
    if event == "reminder":
        payload["priority"] = 4
        payload["tags"] = ["alarm_clock"]
    else:
        payload["priority"] = 3
        payload["tags"] = ["robot"]
    headers: dict[str, str] = {}
    if config.NTFY_TOKEN:
        headers["Authorization"] = f"Bearer {config.NTFY_TOKEN}"
    try:
        r = httpx.post(config.NTFY_URL, json=payload, headers=headers, timeout=8)
        if r.status_code >= 400:
            log.warning("ntfy respondeu HTTP %s", r.status_code)
            return False
        return True
    except httpx.HTTPError as exc:
        log.warning("ntfy falhou: %s", exc)
        return False


def send_discord(message: str, title: str = "Sexta-Feira", url: str = "") -> bool:
    """Envia um aviso para um canal do Discord via webhook. Nunca lanca excecao."""
    target = (url or config.DISCORD_WEBHOOK_URL).strip()
    if not target:
        return False
    body = {
        "username": "Sexta-Feira",
        "embeds": [
            {
                "title": (title or "Sexta-Feira")[:250],
                "description": (message or "")[:4000],
                "color": 0xE11D2E,
            }
        ],
    }
    try:
        r = httpx.post(target, json=body, timeout=8)
        if r.status_code >= 400:
            log.warning("Discord respondeu HTTP %s", r.status_code)
            return False
        return True
    except httpx.HTTPError as exc:
        log.warning("Discord falhou: %s", exc)
        return False


# ------------------------------------------------------------------ notas markdown
_BAD_FILENAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _notes_dir() -> Path:
    d = Path(config.NOTES_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _note_path(title: str) -> Path:
    base = _BAD_FILENAME.sub(" ", title or "").strip(" .")
    base = re.sub(r"\s+", " ", base)[:80] or f"nota_{datetime.now():%Y%m%d_%H%M%S}"
    if not base.lower().endswith(".md"):
        base += ".md"
    return _notes_dir() / base


def save_note(title: str, content: str, append: bool = False) -> str:
    """Cria/atualiza uma nota markdown (ou acrescenta um bloco se append=True)."""
    content = (content or "").strip()
    if not content:
        return "ERRO: nota vazia."
    title = (title or "").strip() or f"Nota {datetime.now():%d/%m/%Y %H:%M}"
    p = _note_path(title)
    try:
        if p.exists() and append:
            with p.open("a", encoding="utf-8") as fh:
                fh.write(f"\n\n---\n\n{content}\n")
            action = "adicionado a"
        elif p.exists():
            p.write_text(f"# {title}\n\n{content}\n", encoding="utf-8")
            action = "atualizada"
        else:
            stamp = datetime.now().strftime("%d/%m/%Y %H:%M")
            p.write_text(f"# {title}\n\n_Registrado em {stamp}_\n\n{content}\n", encoding="utf-8")
            action = "criada"
        return f"Nota {action}: {p}"
    except OSError as exc:
        return f"ERRO ao salvar nota: {exc}"


def list_notes() -> str:
    """Lista as notas mais recentes (nome e data)."""
    try:
        files = sorted(_notes_dir().glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)[:30]
    except OSError as exc:
        return f"ERRO ao listar notas: {exc}"
    if not files:
        return "(nenhuma nota salva ainda)"
    return "\n".join(
        f"- {f.stem} ({datetime.fromtimestamp(f.stat().st_mtime):%d/%m/%Y %H:%M})"
        for f in files
    )


# ------------------------------------------------------------------ clima (Open-Meteo)
_WMO: dict[int, str] = {
    0: "ceu limpo",
    1: "predominantemente limpo",
    2: "parcialmente nublado",
    3: "nublado",
    45: "nevoeiro",
    48: "nevoeiro com geada",
    51: "garoa fraca",
    53: "garoa moderada",
    55: "garoa forte",
    56: "garoa congelante fraca",
    57: "garoa congelante forte",
    61: "chuva fraca",
    63: "chuva moderada",
    65: "chuva forte",
    66: "chuva congelante fraca",
    67: "chuva congelante forte",
    71: "neve fraca",
    73: "neve moderada",
    75: "neve forte",
    77: "graos de neve",
    80: "pancadas de chuva fracas",
    81: "pancadas de chuva moderadas",
    82: "pancadas de chuva fortes",
    85: "pancadas de neve fracas",
    86: "pancadas de neve fortes",
    95: "trovoada",
    96: "trovoada com granizo leve",
    99: "trovoada com granizo forte",
}


def _wmo(code: Any) -> str:
    try:
        return _WMO.get(int(code), f"codigo meteorologico {code}")
    except (TypeError, ValueError):
        return "condicao desconhecida"


def _geocode(city: str) -> dict | None:
    r = httpx.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "language": "pt", "format": "json"},
        timeout=15,
    )
    r.raise_for_status()
    results = r.json().get("results") or []
    return results[0] if results else None


def _ip_location() -> dict | None:
    """Localizacao aproximada por IP (sem chave, usada so se nao houver cidade)."""
    r = httpx.get("https://ipwho.is/", timeout=10)
    r.raise_for_status()
    data = r.json()
    if not data.get("success", True) or data.get("latitude") is None:
        return None
    return data


def get_weather(city: str = "", days: int = 3) -> str:
    """Clima atual e previsao (Open-Meteo, gratuito e sem chave)."""
    try:
        days = max(1, min(7, int(days or 3)))
    except (TypeError, ValueError):
        days = 3
    query = (city or config.CITY).strip()
    try:
        if query:
            geo = _geocode(query)
            if not geo:
                return f"Cidade nao encontrada: {query}. Tente 'Cidade, UF' ou 'Cidade, Pais'."
            lat, lon = geo["latitude"], geo["longitude"]
            label = str(geo.get("name") or query)
            if geo.get("admin1"):
                label += f", {geo['admin1']}"
            if geo.get("country"):
                label += f", {geo['country']}"
        else:
            ip = _ip_location()
            if not ip:
                return "ERRO: nao consegui localizar sua cidade. Informe a cidade ou configure SEXTA_CITY no .env."
            lat, lon = ip["latitude"], ip["longitude"]
            parts = [str(ip.get(k)) for k in ("city", "region", "country") if ip.get(k)]
            label = ", ".join(parts) or "sua regiao"
        r = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": (
                    "temperature_2m,relative_humidity_2m,apparent_temperature,"
                    "precipitation,weather_code,wind_speed_10m"
                ),
                "daily": (
                    "weather_code,temperature_2m_max,temperature_2m_min,"
                    "precipitation_probability_max"
                ),
                "timezone": "auto",
                "forecast_days": days,
            },
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return f"ERRO ao consultar o clima: {exc}"

    cur = data.get("current") or {}
    daily = data.get("daily") or {}
    try:
        temp = float(cur.get("temperature_2m"))
        feels = float(cur.get("apparent_temperature"))
        hum = cur.get("relative_humidity_2m")
        wind = cur.get("wind_speed_10m")
        rain = cur.get("precipitation")
        now_line = (
            f"Agora: {temp:.1f} C (sensacao {feels:.1f} C), {_wmo(cur.get('weather_code'))}, "
            f"umidade {hum}%, vento {wind} km/h, chuva {rain} mm"
        )
    except (TypeError, ValueError):
        now_line = "Agora: dados indisponiveis."
    lines = [f"Clima em {label}:", now_line, f"Previsao ({days} dia(s)):"]
    times = daily.get("time") or []
    for i, day in enumerate(times):
        try:
            lo = float(daily["temperature_2m_min"][i])
            hi = float(daily["temperature_2m_max"][i])
            code = (daily.get("weather_code") or [None])[i]
            prob = (daily.get("precipitation_probability_max") or [None])[i]
            try:
                d = datetime.strptime(str(day), "%Y-%m-%d")
                day_txt = f"{d:%d/%m} ({['seg', 'ter', 'qua', 'qui', 'sex', 'sab', 'dom'][d.weekday()]})"
            except ValueError:
                day_txt = str(day)
            rain_txt = f", chuva {prob}%" if prob is not None else ""
            lines.append(f"- {day_txt}: {lo:.1f} C a {hi:.1f} C{rain_txt} - {_wmo(code)}")
        except (IndexError, KeyError, TypeError, ValueError):
            continue
    return "\n".join(lines)


# ------------------------------------------------------------------ calendario .ics
def calendar_configured() -> bool:
    return bool(config.CALENDAR_ICS_URLS)


def _to_local_naive(value: Any) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone().replace(tzinfo=None)
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    raise TypeError(f"data invalida: {value!r}")


def _events_from_ics(
    ics_bytes: bytes, start: datetime, end: datetime
) -> list[tuple[datetime, datetime | None, str, str]]:
    """Extrai eventos (inclusive recorrentes) de um .ics entre start e end."""
    import icalendar
    import recurring_ical_events

    cal = icalendar.Calendar.from_ical(ics_bytes)
    occurrences = recurring_ical_events.of(cal).between(start, end)
    out: list[tuple[datetime, datetime | None, str, str]] = []
    for ev in occurrences:
        try:
            raw_start = ev.decoded("DTSTART")
            s = _to_local_naive(raw_start)
            raw_end = ev.decoded("DTEND") if ev.get("DTEND") is not None else None
            e = _to_local_naive(raw_end) if raw_end is not None else None
        except Exception:  # noqa: BLE001
            continue
        summary = str(ev.get("SUMMARY") or "(sem titulo)").strip()
        location = str(ev.get("LOCATION") or "").strip()
        out.append((s, e, summary, location))
    out.sort(key=lambda item: (item[0], item[2]))
    return out


def calendar_agenda(days: int = 7, limit: int = 20) -> str:
    """Lista os proximos compromissos das agendas .ics configuradas."""
    urls = config.CALENDAR_ICS_URLS
    if not urls:
        return (
            "ERRO: calendario nao configurado. Coloque no .env a URL .ics da sua agenda "
            "(ex.: SEXTA_CALENDAR_ICS_URL=https://calendar.google.com/calendar/ical/.../basic.ics)."
        )
    try:
        import icalendar  # noqa: F401
        import recurring_ical_events  # noqa: F401
    except ImportError:
        return (
            "ERRO: dependencias de calendario ausentes. Reinstale com o extra [full]: "
            "uv tool install --force \"sexta-feira[full] @ git+https://github.com/kokimotoghot/sexta-feira.git\""
        )
    try:
        days = max(1, min(31, int(days or 7)))
    except (TypeError, ValueError):
        days = 7
    now = datetime.now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=days)
    events: list[tuple[datetime, datetime | None, str, str]] = []
    failed = 0
    for url in urls:
        fetch_url = url.replace("webcal://", "https://", 1)
        try:
            r = httpx.get(fetch_url, timeout=20, follow_redirects=True, headers={"User-Agent": "Sexta-Feira/0.1"})
            r.raise_for_status()
            events.extend(_events_from_ics(r.content, start, end))
        except Exception as exc:  # noqa: BLE001
            failed += 1
            log.warning("Falha ao ler calendario: %s", exc)
    # tira eventos ja terminados (mantem dia inteiro de hoje)
    upcoming = []
    for s, e, summary, location in events:
        if e is not None and e <= now:
            continue
        upcoming.append((s, e, summary, location))
    if not upcoming:
        if failed == len(urls):
            return "ERRO: nao consegui baixar a agenda .ics (verifique a URL configurada)."
        return f"Nenhum compromisso nos proximos {days} dia(s)."
    weekdays = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]
    lines = [f"Agenda dos proximos {days} dia(s):"]
    for s, e, summary, location in upcoming[:limit]:
        day_txt = f"{s:%d/%m} ({weekdays[s.weekday()]})"
        all_day = s.time() == datetime.min.time()
        if all_day:
            when = f"{day_txt} — dia inteiro"
        elif e is not None:
            if e.date() == s.date():
                when = f"{day_txt} {s:%H:%M}-{e:%H:%M}"
            else:
                when = f"{day_txt} {s:%H:%M} ate {e:%d/%m %H:%M}"
        else:
            when = f"{day_txt} {s:%H:%M}"
        loc = f" ({location})" if location else ""
        lines.append(f"- {when} — {summary}{loc}")
    if len(upcoming) > limit:
        lines.append(f"... e mais {len(upcoming) - limit} compromisso(s).")
    if failed:
        lines.append(f"(aviso: {failed} agenda(s) nao puderam ser lidas)")
    return "\n".join(lines)


# ------------------------------------------------------------------ Home Assistant
def ha_configured() -> bool:
    return bool(config.HOME_ASSISTANT_URL and config.HOME_ASSISTANT_TOKEN)


def _ha_headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {config.HOME_ASSISTANT_TOKEN}",
        "Content-Type": "application/json",
    }


def _ha_name(state: dict) -> str:
    attrs = state.get("attributes") or {}
    return str(attrs.get("friendly_name") or state.get("entity_id") or "?")


def home_status(entity_id: str = "") -> str:
    """Consulta uma entidade ou o resumo das luzes/tomadas/climas do Home Assistant."""
    if not ha_configured():
        return (
            "ERRO: Home Assistant nao configurado. Defina SEXTA_HOME_ASSISTANT_URL e "
            "SEXTA_HOME_ASSISTANT_TOKEN no .env."
        )
    url = config.HOME_ASSISTANT_URL
    try:
        if entity_id:
            r = httpx.get(f"{url}/api/states/{entity_id}", headers=_ha_headers(), timeout=10)
            if r.status_code == 404:
                return f"Entidade nao encontrada: {entity_id}"
            r.raise_for_status()
            s = r.json()
            attrs = s.get("attributes") or {}
            unit = f" {attrs['unit_of_measurement']}" if attrs.get("unit_of_measurement") else ""
            return f"{_ha_name(s)} ({s.get('entity_id')}): {s.get('state')}{unit}"
        r = httpx.get(f"{url}/api/states", headers=_ha_headers(), timeout=15)
        r.raise_for_status()
        states = r.json()
    except httpx.HTTPError as exc:
        return f"ERRO no Home Assistant: {exc}"
    if not isinstance(states, list):
        return "ERRO: resposta inesperada do Home Assistant."
    domains = (
        "light", "switch", "climate", "lock", "cover", "fan",
        "media_player", "scene", "script", "automation", "input_boolean",
    )
    rows = [s for s in states if str(s.get("entity_id", "")).split(".")[0] in domains]
    rows.sort(key=lambda s: (str(s.get("entity_id", "")).split(".")[0], _ha_name(s).lower()))
    if not rows:
        return f"Home Assistant conectado: {len(states)} entidades, nenhuma controlavel encontrada."
    lines = [f"Home Assistant: {len(states)} entidades, {len(rows)} controlaveis:"]
    for s in rows[:40]:
        lines.append(f"- {_ha_name(s)} ({s.get('entity_id')}): {s.get('state')}")
    if len(rows) > 40:
        lines.append(f"... e mais {len(rows) - 40}.")
    return "\n".join(lines)


def home_control(entity_id: str, action: str = "toggle") -> str:
    """Liga, desliga ou alterna uma entidade do Home Assistant."""
    if not ha_configured():
        return (
            "ERRO: Home Assistant nao configurado. Defina SEXTA_HOME_ASSISTANT_URL e "
            "SEXTA_HOME_ASSISTANT_TOKEN no .env."
        )
    action = (action or "toggle").strip().lower()
    if action not in ("turn_on", "turn_off", "toggle"):
        return "ERRO: acao invalida. Use turn_on, turn_off ou toggle."
    if not (entity_id or "").strip():
        return "ERRO: informe a entidade (ex.: light.sala)."
    try:
        r = httpx.post(
            f"{config.HOME_ASSISTANT_URL}/api/services/homeassistant/{action}",
            headers=_ha_headers(),
            json={"entity_id": entity_id.strip()},
            timeout=10,
        )
        if r.status_code >= 400:
            return f"ERRO no Home Assistant: HTTP {r.status_code} {r.text[:200]}"
        return f"Home Assistant: {action} enviado para {entity_id.strip()}."
    except httpx.HTTPError as exc:
        return f"ERRO no Home Assistant: {exc}"


# ------------------------------------------------------------------ status
def status() -> dict[str, Any]:
    """Resumo das integracoes para `sexta doctor` e /api/v1/status."""
    return {
        "ntfy": bool(config.NTFY_TOPIC),
        "discord": bool(config.DISCORD_WEBHOOK_URL),
        "weather": True,
        "city": config.CITY or "(por IP)",
        "calendar": len(config.CALENDAR_ICS_URLS),
        "home_assistant": ha_configured(),
        "notes_dir": str(config.NOTES_DIR),
        "telegram": bool(config.TELEGRAM_TOKEN),
        "webhook": bool(config.WEBHOOK_URL),
    }
