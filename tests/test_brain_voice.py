from __future__ import annotations

from sexta import brain, config, voice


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
