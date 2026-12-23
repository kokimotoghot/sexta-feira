from __future__ import annotations

import time

import pytest

from sexta import config, memory


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)


def test_remember_recall_and_profile():
    assert memory.remember("Gosto de cafe sem acucar", layer="preferencia", tags="cafe,rotina") == "Memorizado."
    memory.remember("O usuario se chama Senhor", layer="perfil")
    memory.remember("fato isolado", layer="fato")
    found = memory.recall("cafe")
    assert "Gosto de cafe sem acucar" in found
    assert "preferencia" in found
    profile = memory.profile_context()
    assert "O usuario se chama Senhor" in profile
    assert "Gosto de cafe sem acucar" in profile
    assert "fato isolado" not in profile
    assert "fato isolado" in memory.recall("fato isolado")


def test_episodes_by_session():
    memory.add_episode("s1", "usuario", "ola")
    memory.add_episode("s1", "sexta", "ola, senhor")
    memory.add_episode("s2", "usuario", "outra sessao")
    eps = memory.recent_episodes("s1", limit=10)
    assert [e["role"] for e in eps] == ["usuario", "sexta"]
    assert eps[-1]["text"] == "ola, senhor"


def test_reminders_flow():
    rid = memory.add_reminder("tirar o cafe", time.time() - 1)
    due = memory.due_reminders()
    assert any(r["id"] == rid for r in due)
    memory.mark_reminder_notified(rid)
    assert memory.due_reminders() == []
    assert any(r["id"] == rid for r in memory.list_reminders())
    assert memory.cancel_reminder(rid) is True
    assert memory.cancel_reminder(rid) is False
    assert all(r["id"] != rid for r in memory.list_reminders())
