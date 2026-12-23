from __future__ import annotations

import numpy as np
import pytest

from sexta import autostart, brain, config, voice


def test_normalize_message_turns_arguments_into_json_string():
    msg = brain._normalize_message(
        {"content": " ok ", "tool_calls": [{"function": {"name": "run_shell", "arguments": {"command": "dir"}}}]}
    )
    assert msg["content"] == "ok"
    call = msg["tool_calls"][0]
    assert call["id"] == "call_0"
    assert isinstance(call["function"]["arguments"], str)
    assert "dir" in call["function"]["arguments"]


def test_candidate_order_respects_configured_keys(monkeypatch):
    monkeypatch.setattr(config, "NVIDIA_API_KEY", "nvapi-x")
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "PROVIDER", "auto")
    names = [name for name, _ in brain._candidates()]
    assert names == ["nvidia", "ollama"]


def test_forced_provider_goes_first(monkeypatch):
    monkeypatch.setattr(config, "NVIDIA_API_KEY", "nvapi-x")
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "PROVIDER", "ollama")
    names = [name for name, _ in brain._candidates()]
    assert names[0] == "ollama" and "nvidia" in names


def test_voice_helpers():
    assert voice.clean_for_speech("**Ola**, senhor! Veja https://exemplo.com") == "Ola, senhor! Veja"
    onnx, meta = voice.voice_urls("pt_BR-faber-medium")
    assert onnx.endswith("pt_BR-faber-medium.onnx")
    assert meta.endswith("pt_BR-faber-medium.onnx.json")
    assert "/pt/pt_BR/faber/medium/" in onnx


def test_transcribe_silence_never_reaches_whisper(monkeypatch):
    def boom():
        raise AssertionError("Whisper nao deveria ser chamado para silencio/ruido fraco")

    monkeypatch.setattr(voice, "_whisper", boom)
    assert voice.transcribe(np.zeros(voice.SR, dtype=np.float32)) == ""
    assert voice.transcribe(np.full(voice.SR, 0.001, dtype=np.float32)) == ""
    assert voice.transcribe(np.zeros(10, dtype=np.float32)) == ""


def test_listen_and_mic_info_without_microphone(monkeypatch):
    monkeypatch.setattr(voice, "find_input_device", lambda: None)
    info = voice.mic_info()
    assert info == {"available": False, "device": None, "name": ""}
    assert voice.has_microphone() is False
    with pytest.raises(RuntimeError):
        voice.listen_once()


def test_autostart_command_points_to_desktop():
    cmd = autostart.desktop_command()
    assert "sexta-desktop" in cmd or "-m sexta.desktop" in cmd
