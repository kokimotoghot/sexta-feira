from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from sexta import config, tools


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(tools, "HOME", tmp_path)


def test_file_tools_roundtrip():
    assert "gravado" in tools.write_file("sub/nota.txt", "linha 1")
    assert "adicionado" in tools.append_file("sub/nota.txt", "\nlinha 2")
    assert tools.read_file("sub/nota.txt") == "linha 1\nlinha 2"
    assert "nota.txt" in tools.list_dir("sub")


def test_delete_requires_permission(monkeypatch):
    tools.write_file("apagar.txt", "x")
    assert "RECUSADO" in tools.delete_path("apagar.txt")
    monkeypatch.setattr(config, "ALLOW_DANGEROUS", True)
    assert "Removido" in tools.delete_path("apagar.txt")
    assert "RECUSADO" in tools.delete_path(".") or "nao apago" in tools.delete_path(".")


def test_run_shell_refuses_destructive_and_runs_safe():
    assert "RECUSADO" in tools.run_shell("format C:")
    out = tools.run_shell("Write-Output ola")
    assert "ola" in out.lower()


def test_parse_when_relative_and_clock():
    now = datetime.now()
    due = tools.parse_when("10m")
    assert timedelta(minutes=9) < due - now < timedelta(minutes=11)
    due2 = tools.parse_when("1h30m")
    assert timedelta(minutes=89) < due2 - now < timedelta(minutes=91)
    clock = tools.parse_when("23:59")
    assert clock.hour == 23 and clock.minute == 59 and clock > now
    with pytest.raises(ValueError):
        tools.parse_when("qualquer coisa")


def test_reminder_tools():
    result = tools.set_reminder("beber agua", "15m")
    assert "agendado" in result
    listed = tools.list_reminders()
    assert "beber agua" in listed
    rid = int(result.split("#")[1].split()[0])
    assert "cancelado" in tools.cancel_reminder(rid)
    assert "nenhum" in tools.list_reminders()


def test_schemas_and_unknown_tool():
    names = [*tools.TOOLS, "nao_existe"]
    schemas = tools.schemas(names)
    assert len(schemas) == len(tools.TOOLS)
    for extra in ("get_weather", "calendar_agenda", "save_note", "list_notes", "home_status", "home_control"):
        assert extra in tools.TOOLS
    assert "desconhecida" in tools.run("nao_existe", {})
    assert "argumentos invalidos" in tools.run("read_file", {"foo": 1})
