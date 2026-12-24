from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sexta import brain, config, integrations, notify


class FakeResp:
    def __init__(self, json_data=None, content=b"", status_code=200):
        self._json = json_data
        self.content = content
        self.status_code = status_code
        self.text = ""

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise integrations.httpx.HTTPStatusError(
                f"HTTP {self.status_code}", request=None, response=None
            )


# ------------------------------------------------------------------ notas
def test_notes_create_append_list(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "NOTES_DIR", tmp_path / "notes")
    assert "criada" in integrations.save_note("Ideias: app/novo?", "Primeira ideia")
    p = tmp_path / "notes" / "Ideias app novo.md"
    assert p.exists()
    assert "# Ideias: app/novo?" in p.read_text(encoding="utf-8")
    assert "adicionado" in integrations.save_note("Ideias: app/novo?", "Segunda ideia", append=True)
    text = p.read_text(encoding="utf-8")
    assert "Primeira ideia" in text and "Segunda ideia" in text
    assert "Ideias app novo" in integrations.list_notes()
    assert "ERRO" in integrations.save_note("x", "   ")


# ------------------------------------------------------------------ ntfy / Discord / notify
def test_ntfy_send_payload(monkeypatch):
    calls = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.update(url=url, json=json, headers=headers or {})
        return FakeResp(status_code=200, json_data={"ok": True})

    monkeypatch.setattr(integrations.httpx, "post", fake_post)
    monkeypatch.setattr(config, "NTFY_TOPIC", "")
    assert integrations.send_ntfy("oi") is False
    monkeypatch.setattr(config, "NTFY_TOPIC", "sexta-teste")
    monkeypatch.setattr(config, "NTFY_TOKEN", "tk_123")
    assert integrations.send_ntfy("Bom dia", title="Sexta", event="reminder") is True
    assert calls["url"] == config.NTFY_URL
    assert calls["json"]["topic"] == "sexta-teste"
    assert calls["json"]["message"] == "Bom dia"
    assert calls["json"]["priority"] == 4
    assert calls["headers"]["Authorization"] == "Bearer tk_123"


def test_discord_send_and_failure(monkeypatch):
    calls = {}

    def fake_post(url, json=None, timeout=None):
        calls.update(url=url, json=json)
        return FakeResp(status_code=204)

    monkeypatch.setattr(integrations.httpx, "post", fake_post)
    monkeypatch.setattr(config, "DISCORD_WEBHOOK_URL", "")
    assert integrations.send_discord("oi") is False
    monkeypatch.setattr(config, "DISCORD_WEBHOOK_URL", "https://discord.test/hook")
    assert integrations.send_discord("alerta", title="Sexta") is True
    assert calls["url"] == "https://discord.test/hook"
    assert calls["json"]["embeds"][0]["description"] == "alerta"

    def fail_post(*_a, **_kw):
        raise integrations.httpx.ConnectError("sem rede")

    monkeypatch.setattr(integrations.httpx, "post", fail_post)
    assert integrations.send_discord("alerta") is False


def test_notify_reports_all_channels(monkeypatch):
    monkeypatch.setattr(notify, "toast", lambda *_: True)
    monkeypatch.setattr(notify, "send_webhook", lambda *_: True)
    monkeypatch.setattr(integrations, "send_ntfy", lambda *a, **k: True)
    monkeypatch.setattr(integrations, "send_discord", lambda *a, **k: True)
    out = notify.notify("Titulo", "Mensagem")
    for part in ("toast na tela", "webhook enviado", "ntfy enviado", "Discord enviado"):
        assert part in out

    monkeypatch.setattr(notify, "toast", lambda *_: False)
    monkeypatch.setattr(notify, "send_webhook", lambda *_: False)
    monkeypatch.setattr(integrations, "send_ntfy", lambda *a, **k: False)
    monkeypatch.setattr(integrations, "send_discord", lambda *a, **k: False)
    assert "sem canais disponiveis" in notify.notify("T", "M")


# ------------------------------------------------------------------ clima
def test_weather_by_ip_and_forecast(monkeypatch):
    def fake_get(url, params=None, timeout=None):
        if "ipwho.is" in url:
            return FakeResp(
                json_data={
                    "success": True,
                    "city": "Sao Paulo",
                    "region": "Sao Paulo",
                    "country": "Brasil",
                    "latitude": -23.5,
                    "longitude": -46.6,
                }
            )
        if "forecast" in url:
            assert params["forecast_days"] == 2
            return FakeResp(
                json_data={
                    "current": {
                        "temperature_2m": 26.4,
                        "apparent_temperature": 27.1,
                        "relative_humidity_2m": 65,
                        "precipitation": 0.0,
                        "weather_code": 2,
                        "wind_speed_10m": 12.3,
                    },
                    "daily": {
                        "time": ["2026-12-23", "2026-12-24"],
                        "weather_code": [2, 61],
                        "temperature_2m_max": [30.0, 27.5],
                        "temperature_2m_min": [19.0, 18.5],
                        "precipitation_probability_max": [20, 80],
                    },
                }
            )
        raise AssertionError(f"URL inesperada: {url}")

    monkeypatch.setattr(integrations.httpx, "get", fake_get)
    monkeypatch.setattr(config, "CITY", "")
    out = integrations.get_weather(days=2)
    assert "Sao Paulo, Sao Paulo, Brasil" in out
    assert "26.4 C" in out and "parcialmente nublado" in out
    assert "30.0 C a 30.0" not in out
    assert "19.0 C a 30.0 C" in out and "chuva 20%" in out
    assert "chuva 80%" in out and "chuva fraca" in out


def test_weather_city_geocode_and_not_found(monkeypatch):
    seen = {}

    def fake_get(url, params=None, timeout=None):
        seen.update(url=url, params=params)
        if "geocoding-api" in url:
            return FakeResp(json_data={"results": []})
        raise AssertionError("nao deveria continuar sem cidade")

    monkeypatch.setattr(integrations.httpx, "get", fake_get)
    out = integrations.get_weather("Cidade Inexistente")
    assert "nao encontrada" in out
    assert seen["params"]["name"] == "Cidade Inexistente"
    assert integrations._wmo(0) == "ceu limpo"
    assert "999" in integrations._wmo(999)


# ------------------------------------------------------------------ calendario
def _sample_ics() -> bytes:
    now = datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(hour=15, minute=0, second=0, microsecond=0)
    end = tomorrow + timedelta(hours=1)
    rec_start = (now - timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
    return (
        "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//SextaTest//EN\n"
        "BEGIN:VEVENT\nUID:1\nDTSTAMP:20261223T120000Z\n"
        f"DTSTART:{tomorrow:%Y%m%dT%H%M%SZ}\nDTEND:{end:%Y%m%dT%H%M%SZ}\n"
        "SUMMARY:Reuniao de teste\nLOCATION:Sala 1\nEND:VEVENT\n"
        "BEGIN:VEVENT\nUID:2\nDTSTAMP:20261223T120000Z\n"
        f"DTSTART:{rec_start:%Y%m%dT%H%M%SZ}\nDTEND:{(rec_start + timedelta(hours=1)):%Y%m%dT%H%M%SZ}\n"
        "RRULE:FREQ=DAILY;COUNT=6\nSUMMARY:Rotina diaria\nEND:VEVENT\n"
        "END:VCALENDAR\n"
    ).encode()


def test_calendar_agenda_parses_and_recurs(monkeypatch):
    ics = _sample_ics()
    monkeypatch.setattr(config, "CALENDAR_ICS_URLS", ["https://calendar.test/agenda.ics"])

    def fake_get(url, timeout=None, follow_redirects=None, headers=None):
        assert url == "https://calendar.test/agenda.ics"
        return FakeResp(content=ics)

    monkeypatch.setattr(integrations.httpx, "get", fake_get)
    out = integrations.calendar_agenda(days=4)
    assert "Agenda dos proximos 4 dia(s)" in out
    assert "Reuniao de teste" in out and "(Sala 1)" in out
    assert "Rotina diaria" in out
    assert out.count("Rotina diaria") >= 2


def test_calendar_not_configured_and_bad_url(monkeypatch):
    monkeypatch.setattr(config, "CALENDAR_ICS_URLS", [])
    assert "ERRO" in integrations.calendar_agenda()
    monkeypatch.setattr(config, "CALENDAR_ICS_URLS", ["https://calendar.test/quebrado.ics"])

    def boom(*_a, **_kw):
        raise integrations.httpx.ConnectError("offline")

    monkeypatch.setattr(integrations.httpx, "get", boom)
    assert "ERRO" in integrations.calendar_agenda()


# ------------------------------------------------------------------ Home Assistant
def test_home_assistant_status_and_control(monkeypatch):
    monkeypatch.setattr(config, "HOME_ASSISTANT_URL", "")
    monkeypatch.setattr(config, "HOME_ASSISTANT_TOKEN", "")
    assert "ERRO" in integrations.home_status()
    monkeypatch.setattr(config, "HOME_ASSISTANT_URL", "http://homeassistant.local:8123")
    monkeypatch.setattr(config, "HOME_ASSISTANT_TOKEN", "tok")
    states = [
        {"entity_id": "light.sala", "state": "on", "attributes": {"friendly_name": "Luz da Sala"}},
        {"entity_id": "sensor.temp", "state": "24", "attributes": {"friendly_name": "Temperatura"}},
        {"entity_id": "switch.cafe", "state": "off", "attributes": {}},
    ]
    posted = {}

    def fake_get(url, headers=None, timeout=None):
        assert headers["Authorization"] == "Bearer tok"
        if url.endswith("/api/states"):
            return FakeResp(json_data=states)
        if url.endswith("/api/states/light.sala"):
            return FakeResp(json_data=states[0])
        return FakeResp(status_code=404)

    def fake_post(url, headers=None, json=None, timeout=None):
        posted.update(url=url, json=json, headers=headers)
        return FakeResp(json_data=[])

    monkeypatch.setattr(integrations.httpx, "get", fake_get)
    monkeypatch.setattr(integrations.httpx, "post", fake_post)
    out = integrations.home_status()
    assert "Luz da Sala (light.sala): on" in out
    assert "switch.cafe (switch.cafe): off" in out
    assert "sensor.temp" not in out
    assert "light.sala): on" in integrations.home_status("light.sala")
    assert "turn_on enviado" in integrations.home_control("light.sala", "turn_on")
    assert posted["url"].endswith("/api/services/homeassistant/turn_on")
    assert posted["json"] == {"entity_id": "light.sala"}
    assert "ERRO" in integrations.home_control("light.sala", "explodir")
    assert integrations.status()["home_assistant"] is True


def test_status_shape(monkeypatch):
    st = integrations.status()
    for key in ("ntfy", "discord", "weather", "calendar", "home_assistant", "notes_dir"):
        assert key in st
