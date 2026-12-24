from __future__ import annotations

import json
import os

import pytest
from fastapi.testclient import TestClient

from sexta import autostart, config, server, settings, voice


@pytest.fixture()
def sandbox(tmp_path):
    old_env = dict(os.environ)
    old_home, old_data = config.HOME, config.DATA
    home = tmp_path / "home"
    home.mkdir()
    (home / ".env").write_text(
        "# comentario importante\n"
        "NVIDIA_API_KEY=nvapi-antiga\n"
        "SEXTA_CITY=Recife\n"
        "SEXTA_OUTPUT_DEVICE=LG TV\n"
        "OUTRA_COISA=fica\n",
        encoding="utf-8",
    )
    config.HOME = home
    config.DATA = home / "data"
    config.DATA.mkdir()
    for key in list(os.environ):
        if key.startswith("SEXTA_") or key in {
            "NVIDIA_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST",
        }:
            os.environ.pop(key, None)
    config._load_env(home / ".env")
    config.reload()
    yield home
    os.environ.clear()
    os.environ.update(old_env)
    config.HOME = old_home
    config.DATA = old_data
    config.reload()


def _fields(payload: dict) -> dict[str, dict]:
    return {f["key"]: f for g in payload["groups"] for f in g["fields"]}


def test_public_payload_masks_secrets(sandbox, monkeypatch):
    monkeypatch.setattr(autostart, "is_enabled", lambda: True)
    monkeypatch.setattr(
        voice,
        "list_output_devices",
        lambda: [{"value": "4", "name": "LG TV", "label": "4 — LG TV"}],
    )
    monkeypatch.setattr(voice, "list_input_devices", lambda: [])
    payload = settings.public_payload()
    fields = _fields(payload)
    assert fields["NVIDIA_API_KEY"]["value"] == ""
    assert fields["NVIDIA_API_KEY"]["configured"] is True
    assert "nvapi-antiga" not in json.dumps(payload)
    assert fields["SEXTA_CITY"]["value"] == "Recife"
    assert fields["SEXTA_OUTPUT_DEVICE"]["value"] == "LG TV"
    assert [o["value"] for o in fields["SEXTA_AUTOSTART"]["options"]] == []
    assert fields["SEXTA_AUTOSTART"]["value"] is True
    assert fields["SEXTA_PROVIDER"]["options"][0]["value"] == "auto"


def test_apply_updates_writes_env_and_applies_live(sandbox, monkeypatch):
    enabled = {"value": False}
    monkeypatch.setattr(autostart, "is_enabled", lambda: enabled["value"])

    def fake_enable():
        enabled["value"] = True
        return "ligado"

    def fake_disable():
        enabled["value"] = False
        return "desligado"

    monkeypatch.setattr(autostart, "enable", fake_enable)
    monkeypatch.setattr(autostart, "disable", fake_disable)
    resets = {"devices": 0, "models": 0}
    monkeypatch.setattr(voice, "reset_devices", lambda: resets.__setitem__("devices", resets["devices"] + 1))
    monkeypatch.setattr(voice, "reset_models", lambda: resets.__setitem__("models", resets["models"] + 1))

    result = settings.apply_updates(
        {
            "SEXTA_CITY": "São Paulo",
            "SEXTA_NVIDIA_REASONING": "low",
            "SEXTA_ALLOW_DANGEROUS": True,
            "NVIDIA_API_KEY": "   ",  # em branco = mantem a atual
            "SEXTA_STT_MODEL": "base",
            "SEXTA_PORT": 8200,
            "SEXTA_OUTPUT_DEVICE": "",
            "SEXTA_AUTOSTART": True,
        }
    )
    env_text = (sandbox / ".env").read_text(encoding="utf-8")
    assert "# comentario importante" in env_text
    assert "OUTRA_COISA=fica" in env_text
    assert "NVIDIA_API_KEY=nvapi-antiga" in env_text
    assert "SEXTA_CITY=São Paulo" in env_text
    assert "SEXTA_PORT=8200" in env_text
    assert "SEXTA_ALLOW_DANGEROUS=1" in env_text
    assert "SEXTA_AUTOSTART" not in env_text
    assert config.CITY == "São Paulo"
    assert config.NVIDIA_REASONING == "low"
    assert config.ALLOW_DANGEROUS is True
    assert config.NVIDIA_API_KEY == "nvapi-antiga"
    assert config.STT_MODEL == "base"
    assert config.PORT == 8200
    assert config.OUTPUT_DEVICE == ""
    assert enabled["value"] is True
    assert resets == {"devices": 1, "models": 1}
    assert "Porta do painel web" in result["restart_required"]
    assert "Cidade padrão do clima" in result["applied"]
    assert result["ok"] is True
    assert _fields(result["settings"])["SEXTA_CITY"]["value"] == "São Paulo"
    assert _fields(result["settings"])["SEXTA_AUTOSTART"]["value"] is True

    # limpar segredo e voltar campo comum ao padrao; desligar autostart
    res = settings.apply_updates({"SEXTA_AUTOSTART": False}, ["NVIDIA_API_KEY", "SEXTA_STT_MODEL"])
    assert config.NVIDIA_API_KEY == ""
    assert config.STT_MODEL == "small"
    assert enabled["value"] is False
    env_text = (sandbox / ".env").read_text(encoding="utf-8")
    assert "NVIDIA_API_KEY=\n" in env_text or env_text.rstrip().endswith("NVIDIA_API_KEY=")
    assert "SEXTA_STT_MODEL=\n" in env_text or env_text.rstrip().endswith("SEXTA_STT_MODEL=")
    assert _fields(res["settings"])["NVIDIA_API_KEY"]["configured"] is False
    assert any("NVIDIA_API_KEY" in label for label in res["applied"])


def test_apply_updates_validates_before_writing(sandbox):
    before = (sandbox / ".env").read_text(encoding="utf-8")
    with pytest.raises(ValueError):
        settings.apply_updates({"SEXTA_PORT": 70000})
    with pytest.raises(ValueError):
        settings.apply_updates({"SEXTA_CITY": "Recife", "SEXTA_PROVIDER": "inexistente"})
    with pytest.raises(ValueError):
        settings.apply_updates({"NAO_EXISTE": "x"})
    assert (sandbox / ".env").read_text(encoding="utf-8") == before
    assert config.CITY == "Recife"


def test_output_device_accepts_known_name_or_index(sandbox, monkeypatch):
    monkeypatch.setattr(autostart, "is_enabled", lambda: False)
    monkeypatch.setattr(
        voice,
        "list_output_devices",
        lambda: [
            {"value": "4", "name": "LG TV", "label": "4 — LG TV"},
            {"value": "5", "name": "Alto-falantes", "label": "5 — Alto-falantes"},
        ],
    )
    monkeypatch.setattr(voice, "list_input_devices", lambda: [])
    monkeypatch.setattr(voice, "reset_devices", lambda: None)
    res = settings.apply_updates({"SEXTA_OUTPUT_DEVICE": "Alto-falantes"})
    assert config.OUTPUT_DEVICE == "Alto-falantes"
    assert "SEXTA_OUTPUT_DEVICE=Alto-falantes" in (sandbox / ".env").read_text(encoding="utf-8")
    settings.apply_updates({"SEXTA_OUTPUT_DEVICE": "4"})
    assert config.OUTPUT_DEVICE == "4"
    with pytest.raises(ValueError):
        settings.apply_updates({"SEXTA_OUTPUT_DEVICE": "aparelho-que-nao-existe"})
    assert res["ok"] is True


def test_web_settings_endpoints_and_auth(sandbox, monkeypatch):
    enabled = {"value": False}
    monkeypatch.setattr(autostart, "is_enabled", lambda: enabled["value"])
    monkeypatch.setattr(autostart, "enable", lambda: enabled.__setitem__("value", True))
    monkeypatch.setattr(autostart, "disable", lambda: enabled.__setitem__("value", False))
    monkeypatch.setattr(config, "API_TOKEN", "")
    monkeypatch.setattr(
        voice,
        "list_output_devices",
        lambda: [{"value": "4", "name": "LG TV", "label": "4 — LG TV"}],
    )
    monkeypatch.setattr(voice, "list_input_devices", lambda: [])

    with TestClient(server.app) as client:
        page = client.get("/settings")
        assert page.status_code == 200
        assert "Configurações" in page.text
        assert "settings.js" in page.text
        assert client.get("/static/settings.js").status_code == 200
        home = client.get("/").text
        assert 'href="/settings"' in home

        r = client.get("/api/v1/settings")
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True and "nvapi-antiga" not in r.text

        r = client.put("/api/v1/settings", json={"values": {"SEXTA_CITY": "Fortaleza"}, "clear": []})
        assert r.status_code == 200
        assert r.json()["ok"] is True
        assert config.CITY == "Fortaleza"
        assert _fields(r.json()["settings"])["SEXTA_CITY"]["value"] == "Fortaleza"

        r = client.put("/api/v1/settings", json={"values": {"SEXTA_PORT": 99999}})
        assert r.status_code == 400 and r.json()["ok"] is False

        spoken: list[tuple[str, str | None]] = []
        monkeypatch.setattr(voice, "speak", lambda text, device_wanted=None: spoken.append((text, device_wanted)))
        r = client.post("/api/v1/settings/test-voice", json={"device": "4"})
        assert r.status_code == 200 and r.json()["ok"] is True
        assert spoken and spoken[0][1] == "4" and "Teste de voz" in spoken[0][0]

        # com token configurado, a API de configuracoes exige X-API-Key
        monkeypatch.setattr(config, "API_TOKEN", "tok-secreto")
        assert client.get("/api/v1/settings").status_code == 401
        assert client.put("/api/v1/settings", json={"values": {}}).status_code == 401
        assert client.post("/api/v1/settings/test-voice", json={}).status_code == 401
        auth = {"X-API-Key": "tok-secreto"}
        assert client.get("/api/v1/settings", headers=auth).status_code == 200
        r = client.put("/api/v1/settings", json={"values": {"SEXTA_CITY": "Natal"}}, headers=auth)
        assert r.status_code == 200 and config.CITY == "Natal"
