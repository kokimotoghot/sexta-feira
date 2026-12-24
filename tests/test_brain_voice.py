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


def test_wake_regex_accepts_common_whisper_spellings():
    from sexta.desktop import WAKE

    for phrase in ("Sexta", "Sesta.", "Sexta-Feira!", "Seja feira!", "sexta feira, que horas são"):
        assert WAKE.search(phrase), phrase
    assert not WAKE.search("Bom dia")


def test_quick_replies_are_instant_and_local(monkeypatch):
    from datetime import datetime as real_datetime

    from sexta import agents

    class FakeDT:
        @classmethod
        def now(cls):
            return real_datetime(2026, 12, 23, 22, 35)

    monkeypatch.setattr(agents, "datetime", FakeDT)
    assert agents._quick_reply("Que horas são?") == "São 22 horas e 35 minutos, senhor."
    assert agents._quick_reply("Sexta, que horas são?") == "São 22 horas e 35 minutos, senhor."
    assert agents._quick_reply("Que dia é hoje?") == (
        "Hoje é quarta-feira, 23 de dezembro de 2026, senhor."
    )
    assert agents._quick_reply("Oi") == "Olá, senhor. Estou à disposição."
    assert agents._quick_reply("Obrigado") == "De nada, senhor."
    # perguntas que nao sao consulta simples continuam indo para o modelo
    assert agents._quick_reply("Que horas abre o mercado?") is None
    assert agents._quick_reply("Qual a previsao do tempo?") is None


def test_quick_reply_time_edge_cases(monkeypatch):
    from datetime import datetime as real_datetime

    from sexta import agents

    for hour, minute, expected in (
        (1, 0, "É 1 hora em ponto, senhor."),
        (22, 0, "São 22 horas em ponto, senhor."),
        (0, 15, "É meia-noite e 15 minutos, senhor."),
        (1, 5, "É 1 hora e 5 minutos, senhor."),
    ):
        class FakeDT:
            @classmethod
            def now(cls):
                return real_datetime(2026, 12, 23, hour, minute)

        monkeypatch.setattr(agents, "datetime", FakeDT)
        assert agents._quick_reply("que horas são") == expected


def test_nvidia_request_disables_reasoning(monkeypatch):
    monkeypatch.setattr(config, "NVIDIA_API_KEY", "nvapi-teste")
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "PROVIDER", "nvidia")
    monkeypatch.setattr(config, "NVIDIA_REASONING", "none")
    sent: list[dict] = []

    class Resp:
        status_code = 200
        text = ""

        def json(self):
            return {"choices": [{"message": {"content": "ok"}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        sent.append(json)
        return Resp()

    monkeypatch.setattr(brain.httpx, "post", fake_post)
    assert brain.chat([{"role": "user", "content": "oi"}])["content"] == "ok"
    assert sent[0]["reasoning_effort"] == "none"


def test_nvidia_retries_without_reasoning_when_unsupported(monkeypatch):
    sent: list[dict] = []

    class Resp:
        def __init__(self, status_code, text="", content="ok"):
            self.status_code = status_code
            self.text = text
            self._content = content

        def json(self):
            return {"choices": [{"message": {"content": self._content}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        sent.append(dict(json))
        if len(sent) == 1:
            return Resp(400, "Unsupported parameter(s): `reasoning_effort`")
        return Resp(200, content="sem pensar")

    monkeypatch.setattr(brain.httpx, "post", fake_post)
    msg = brain._openai_compatible(
        "nvidia", "https://x", "k", "m", [{"role": "user", "content": "oi"}],
        None, 0.4, 100, extra={"reasoning_effort": "none"},
    )
    assert msg["content"] == "sem pensar"
    assert len(sent) == 2 and "reasoning_effort" in sent[0]
    assert "reasoning_effort" not in sent[1]


def test_ollama_request_disables_thinking(monkeypatch):
    monkeypatch.setattr(config, "OLLAMA_THINK", False)
    sent: list[dict] = []

    class Resp:
        status_code = 200
        text = ""

        def json(self):
            return {"message": {"content": "ok"}}

    def fake_post(url, json=None, timeout=None):
        sent.append(json)
        return Resp()

    monkeypatch.setattr(brain.httpx, "post", fake_post)
    msg = brain._ollama("qwen3.5:2b", [{"role": "user", "content": "oi"}], None, 0.4, 80)
    assert msg["content"] == "ok"
    assert sent[0]["think"] is False


def test_synth_wav_and_speech_chunks(monkeypatch):
    monkeypatch.setattr(voice, "synth", lambda text: np.full(1200, 0.5, dtype=np.float32))
    monkeypatch.setattr(voice, "_piper_rate", lambda: 22050)
    wav = voice.synth_wav("Ola, senhor.")
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    assert len(wav) > 2400
    chunks = voice._speech_chunks("Primeira frase. Segunda frase! Terceira?", max_chars=18)
    assert chunks == ["Primeira frase.", "Segunda frase!", "Terceira?"]
    joined = voice._speech_chunks("Primeira frase. Segunda frase! Terceira?")
    assert joined == ["Primeira frase. Segunda frase! Terceira?"]
