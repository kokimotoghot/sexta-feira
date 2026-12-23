from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sexta import config, notify, server


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "API_TOKEN", "segredo")
    monkeypatch.setattr(server.notify, "notify", lambda title, message, event="notify": "Notificacao: ok.")


@pytest.fixture()
def client():
    with TestClient(server.app) as c:
        yield c


def test_health_and_panel(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["name"] == "Sexta-Feira"
    assert "orquestrador" in body["roles"]
    page = client.get("/")
    assert page.status_code == 200 and "Sexta-Feira" in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200


def test_api_requires_token(client):
    r = client.post("/api/v1/command", json={"text": "ola"})
    assert r.status_code == 401
    r = client.post("/api/v1/command", json={"text": "ola"}, headers={"X-API-Key": "errado"})
    assert r.status_code == 401


def test_api_command_and_chat(client, monkeypatch):
    monkeypatch.setattr(server.agents, "converse", lambda text, session="default": f"ok:{text}:{session}")
    r = client.post(
        "/api/v1/command",
        json={"text": "abrir navegador", "session": "meu-app"},
        headers={"X-API-Key": "segredo"},
    )
    assert r.status_code == 200
    assert r.json() == {"ok": True, "reply": "ok:abrir navegador:meu-app", "session": "meu-app"}
    r2 = client.post("/chat", json={"text": "ola", "session": "web"})
    assert r2.status_code == 200 and r2.json()["reply"] == "ok:ola:web"


def test_api_reminder_and_notify(client):
    headers = {"X-API-Key": "segredo"}
    r = client.post("/api/v1/reminder", json={"text": "pagar boleto", "when": "2h"}, headers=headers)
    assert r.status_code == 200 and r.json()["ok"] is True
    listing = client.get("/api/v1/reminders", headers=headers).json()["reminders"]
    assert any(item["text"] == "pagar boleto" for item in listing)
    rid = next(item["id"] for item in listing if item["text"] == "pagar boleto")
    assert client.delete(f"/api/v1/reminders/{rid}", headers=headers).json()["ok"] is True
    n = client.post("/api/v1/notify", json={"message": "alerta"}, headers=headers)
    assert n.status_code == 200 and n.json()["ok"] is True


def test_api_status_includes_integrations(client):
    r = client.get("/api/v1/status", headers={"X-API-Key": "segredo"})
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True and "integrations" in data
    assert "get_weather" in data["tools"]


def test_webhook_test_without_url(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_URL", "")
    r = client.post("/api/v1/webhook-test", headers={"X-API-Key": "segredo"})
    assert r.json()["ok"] is False
    monkeypatch.setattr(config, "WEBHOOK_URL", "http://example.invalid/hook")
    monkeypatch.setattr(notify, "send_webhook", lambda event, data: True)
    r = client.post("/api/v1/webhook-test", headers={"X-API-Key": "segredo"})
    assert r.json()["ok"] is True
