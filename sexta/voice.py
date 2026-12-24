"""Voz: escuta local (faster-whisper) e fala local (Piper pt-BR) ou nuvem (Edge TTS).

- transcribe(audio) recebe float32 mono a 16 kHz e devolve o texto em portugues.
- speak(text) sintetiza com a voz masculina do Piper e toca no alto-falante.
- edge_mp3(text) gera MP3 com a voz masculina do Edge TTS (usado no Telegram).
- listen_once() grava do microfone ate o silencio.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import re
import threading

import numpy as np

from . import config
from .log import get_logger
from .config import DATA

log = get_logger("sexta.voz")

SR = 16000
VOICE_MODEL = DATA / "voices" / f"{config.PIPER_VOICE}.onnx"

_stt = None
_tts = None
_lock = threading.Lock()
_play_lock = threading.Lock()


def clean_for_speech(text: str) -> str:
    """Remove markdown/URLs para a fala ficar natural."""
    clean = re.sub(r"```.*?```", " ", text, flags=re.S)
    clean = re.sub(r"https?://\S+", " ", clean)
    clean = re.sub(r"[*_#`>\[\]()|]", " ", clean)
    clean = re.sub(r"\s+([,.!?;:])", r"\1", clean)
    return re.sub(r"\s+", " ", clean).strip()


def voice_urls(voice: str | None = None) -> tuple[str, str]:
    voice = voice or config.PIPER_VOICE  # ex.: pt_BR-faber-medium
    parts = voice.split("-")
    if len(parts) != 3:
        raise ValueError(f"Nome de voz Piper invalido: {voice} (esperado locale-nome-qualidade)")
    locale, name, quality = parts
    lang = locale.split("_")[0]
    base = (
        "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
        f"{lang}/{locale}/{name}/{quality}/{voice}"
    )
    return base + ".onnx", base + ".onnx.json"


def _download(url: str, dest) -> None:
    import httpx

    tmp = dest.with_suffix(dest.suffix + ".part")
    log.info("Baixando voz Piper: %s", url)
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as r:
        r.raise_for_status()
        with tmp.open("wb") as fh:
            for chunk in r.iter_bytes(1 << 16):
                fh.write(chunk)
    tmp.replace(dest)


def ensure_voice(voice: str | None = None) -> None:
    """Garante que o modelo Piper (onnx + json) esta em data/voices."""
    voice = voice or config.PIPER_VOICE
    model = DATA / "voices" / f"{voice}.onnx"
    meta = DATA / "voices" / f"{voice}.onnx.json"
    if model.exists() and meta.exists() and model.stat().st_size > 100_000:
        return
    model.parent.mkdir(parents=True, exist_ok=True)
    onnx_url, meta_url = voice_urls(voice)
    _download(meta_url, meta)
    _download(onnx_url, model)


def _whisper():
    global _stt
    with _lock:
        if _stt is None:
            from faster_whisper import WhisperModel

            _stt = WhisperModel(config.STT_MODEL, device="cpu", compute_type="int8", cpu_threads=4)
        return _stt


def _piper():
    global _tts
    with _lock:
        if _tts is None:
            from piper import PiperVoice

            ensure_voice()
            _tts = PiperVoice.load(str(DATA / "voices" / f"{config.PIPER_VOICE}.onnx"))
        return _tts


def prewarm() -> None:
    """Carrega Piper e Whisper em segundo plano para a primeira resposta sair rapido."""
    try:
        _piper()
        _whisper()
        log.info("Modelos de voz prontos (Piper + Whisper)")
    except Exception as exc:  # noqa: BLE001
        log.warning("Nao consegui pre-carregar os modelos de voz: %s", exc)


def reset_devices() -> None:
    """Esquece a saida/entrada escolhidas (apos mudar a configuracao)."""
    global _output_device, _output_resolved, _input_device, _input_checked
    _output_device = None
    _output_resolved = False
    _input_device = None
    _input_checked = False


def reset_models() -> None:
    """Descarrega Piper/Whisper para recarregar com o modelo novo na proxima fala/escuta."""
    global _stt, _tts
    with _lock:
        _stt = None
        _tts = None


def transcribe(audio: np.ndarray) -> str:
    """float32 mono 16 kHz -> texto em portugues (string vazia se nada)."""
    audio = audio.astype(np.float32)
    if len(audio) < SR // 4:
        return ""
    # Silencio/ruido muito baixo: nem chama o Whisper (evita alucinacao).
    if float(np.max(np.abs(audio))) < 0.002:
        return ""
    # Sem initial_prompt: um prompt com "Sexta" fazia o modelo "ouvir" Sexta no silencio.
    segs, _ = _whisper().transcribe(
        audio,
        language="pt",
        beam_size=3,
        vad_filter=False,  # VAD descartava gatilhos curtos ("Sexta") como silencio
        condition_on_previous_text=False,
        without_timestamps=True,
    )
    parts: list[str] = []
    for seg in segs:
        # descarta trechos que o proprio modelo classifica como "sem fala"
        if seg.no_speech_prob > 0.75 and seg.avg_logprob < -0.45:
            continue
        text = seg.text.strip()
        if text:
            parts.append(text)
    return " ".join(parts).strip()


def synth(text: str) -> np.ndarray:
    """Texto -> audio float32 com a voz masculina local do Piper."""
    voice = _piper()
    chunks = []
    for chunk in voice.synthesize(text):
        chunks.append(np.frombuffer(chunk.audio_int16_bytes, dtype=np.int16))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32) / 32768.0


def _piper_rate() -> int:
    try:
        return int(_piper().config.sample_rate)
    except Exception:  # noqa: BLE001
        return 22050


_output_device: int | None = None
_output_resolved = False


def _can_open_output(index: int) -> bool:
    try:
        import sounddevice as sd

        info = sd.query_devices(index)
        sr = int(float(info.get("default_samplerate") or 44100))
        with sd.OutputStream(device=index, samplerate=sr, channels=1, dtype="float32", blocksize=256):
            return True
    except Exception:  # noqa: BLE001
        return False


def _resolve_output_device(wanted: str, warn: bool = True) -> int | None:
    """Indice de saida para o valor de SEXTA_OUTPUT_DEVICE (vazio = padrao)."""
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        if isinstance(devices, dict):
            devices = [devices]
        wanted = (wanted or "").strip()
        if wanted:
            chosen: int | None = None
            if wanted.isdigit():
                idx = int(wanted)
                if idx < len(devices) and int(devices[idx].get("max_output_channels", 0) or 0) > 0:
                    chosen = idx
            else:
                needle = wanted.lower()
                matches = [
                    i
                    for i, d in enumerate(devices)
                    if int(d.get("max_output_channels", 0) or 0) > 0
                    and needle in str(d.get("name", "")).lower()
                ]
                # prefere MME (indice de hostapi menor): costuma reamostrar qualquer taxa
                matches.sort(key=lambda i: (int(devices[i].get("hostapi", 99)), i))
                if matches:
                    chosen = matches[0]
            if chosen is not None and _can_open_output(chosen):
                if warn:
                    log.info("Saida de voz selecionada: %s (%s)", chosen, devices[chosen].get("name"))
                return chosen
            if warn:
                log.warning("SEXTA_OUTPUT_DEVICE=%r nao encontrado; usando a saida padrao", wanted)
        try:
            default = sd.default.device[1]
        except Exception:  # noqa: BLE001
            default = -1
        if default is not None and int(default) >= 0 and _can_open_output(int(default)):
            return int(default)
        for i, d in enumerate(devices):
            if int(d.get("max_output_channels", 0) or 0) > 0 and _can_open_output(i):
                return i
    except Exception:  # noqa: BLE001
        pass
    return None


def find_output_device() -> int | None:
    """Saida para falar: SEXTA_OUTPUT_DEVICE (indice ou parte do nome) ou padrao do sistema."""
    global _output_device, _output_resolved
    if _output_resolved:
        return _output_device
    _output_device = _resolve_output_device(config.OUTPUT_DEVICE)
    _output_resolved = True
    return _output_device


def _device_list(kind: str) -> list[dict]:
    """Saidas (kind='out') ou microfones (kind='in') disponiveis, sem duplicar nomes."""
    key = "max_output_channels" if kind == "out" else "max_input_channels"
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        if isinstance(devices, dict):
            devices = [devices]
        apis = sd.query_hostapis()
        out: list[dict] = []
        seen: set[str] = set()
        for i, d in enumerate(devices):
            if int(d.get(key, 0) or 0) <= 0:
                continue
            name = str(d.get("name", "")).strip()
            norm = name.lower()
            if norm in seen:
                continue
            seen.add(norm)
            api = ""
            try:
                api = str(apis[int(d.get("hostapi", -1))].get("name", ""))
            except Exception:  # noqa: BLE001
                pass
            out.append({"value": str(i), "name": name, "label": f"{i} — {name}" + (f" ({api})" if api else "")})
        return out
    except Exception:  # noqa: BLE001
        return []


def list_output_devices() -> list[dict]:
    return _device_list("out")


def list_input_devices() -> list[dict]:
    return _device_list("in")


def output_info() -> dict:
    """Diagnostico da saida de audio selecionada."""
    device = find_output_device()
    name = ""
    if device is not None:
        try:
            import sounddevice as sd

            name = str(sd.query_devices(device).get("name", ""))
        except Exception:  # noqa: BLE001
            name = ""
    return {"device": device, "name": name}


def play(audio: np.ndarray, rate: int | None = None) -> None:
    if not len(audio):
        return
    import sounddevice as sd

    rate = rate or _piper_rate()
    device = find_output_device()
    with _play_lock:
        sd.play(audio, samplerate=rate, device=device)
        sd.wait()


def _speech_chunks(text: str, max_chars: int = 220) -> list[str]:
    """Quebra a resposta em frases para comecar a falar antes de sintetizar tudo."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?;:])\s+", text) if p.strip()]
    chunks: list[str] = []
    cur = ""
    for part in parts:
        if cur and len(cur) + len(part) + 1 > max_chars:
            chunks.append(cur)
            cur = part
        else:
            cur = (cur + " " + part).strip()
    if cur:
        chunks.append(cur)
    return chunks


def speak(text: str, device_wanted: str | None = None) -> None:
    """Fala em voz alta (local, offline). Sintetiza a proxima frase enquanto a atual toca.

    device_wanted: indice/nome para testar uma saida sem salvar (None = configuracao atual).
    """
    clean = clean_for_speech(text)
    if not clean:
        return
    chunks = _speech_chunks(clean)
    device = (
        find_output_device()
        if device_wanted is None
        else _resolve_output_device(device_wanted, warn=False)
    )
    if len(chunks) == 1:
        with _play_lock:
            audio = synth(chunks[0])
            if len(audio):
                import sounddevice as sd

                sd.play(audio, samplerate=_piper_rate(), device=device)
                sd.wait()
        return
    import sounddevice as sd

    rate = _piper_rate()
    with _play_lock:
        audio = synth(chunks[0])
        for chunk in chunks[1:]:
            if not len(audio):
                audio = synth(chunk)
                continue
            sd.play(audio, samplerate=rate, device=device)
            audio = synth(chunk)  # sintetiza a proxima enquanto a frase atual toca
            sd.wait()
        if len(audio):
            sd.play(audio, samplerate=rate, device=device)
            sd.wait()


def synth_wav(text: str) -> bytes:
    """Texto -> WAV 16-bit mono com a voz local (usado no painel web, sem nuvem)."""
    import io
    import wave

    clean = clean_for_speech(text)
    if not clean:
        return b""
    audio = synth(clean)
    if not len(audio):
        return b""
    pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_piper_rate())
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def edge_mp3(text: str, voice: str | None = None) -> bytes:
    """Gera MP3 com Edge TTS (nuvem, voz masculina pt-BR)."""
    import edge_tts

    clean = clean_for_speech(text)
    if not clean:
        return b""

    async def _run() -> bytes:
        communicate = edge_tts.Communicate(clean[:600], voice or config.VOICE)
        out = bytearray()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                out.extend(chunk["data"])
        return bytes(out)

    return asyncio.run(_run())


_input_device: int | None = None
_input_checked = False


def _can_open_input(index: int) -> bool:
    try:
        import sounddevice as sd

        with sd.InputStream(device=index, samplerate=SR, channels=1, dtype="float32", blocksize=256):
            return True
    except Exception:  # noqa: BLE001
        return False


def find_input_device() -> int | None:
    """Indice de um microfone que realmente abre; SEXTA_INPUT_DEVICE tem preferencia."""
    global _input_device, _input_checked
    if _input_checked and _input_device is not None:
        return _input_device
    try:
        import sounddevice as sd

        try:
            default = sd.default.device[0]
        except Exception:  # noqa: BLE001
            default = -1
        devices = sd.query_devices()
        if isinstance(devices, dict):
            devices = [devices]
        candidates: list[int] = []
        wanted = config.INPUT_DEVICE.strip()
        if wanted:
            matches: list[int] = []
            if wanted.isdigit():
                idx = int(wanted)
                if idx < len(devices) and int(devices[idx].get("max_input_channels", 0) or 0) > 0:
                    matches = [idx]
            else:
                needle = wanted.lower()
                matches = [
                    i
                    for i, d in enumerate(devices)
                    if int(d.get("max_input_channels", 0) or 0) > 0
                    and needle in str(d.get("name", "")).lower()
                ]
                matches.sort(key=lambda i: (int(devices[i].get("hostapi", 99)), i))
            for i in matches:
                if _can_open_input(i):
                    _input_device = i
                    _input_checked = True
                    log.info("Microfone selecionado: %s (%s)", i, devices[i].get("name"))
                    return _input_device
            log.warning("SEXTA_INPUT_DEVICE=%r nao encontrado; usando o padrao", wanted)
        if default is not None and int(default) >= 0:
            candidates.append(int(default))
        # microfones reais primeiro; "Mapeador de som" por ultimo
        for i, d in enumerate(devices):
            name = str(d.get("name", "")).lower()
            if int(d.get("max_input_channels", 0) or 0) > 0 and i not in candidates and "mapeador" not in name:
                candidates.append(i)
        for i, d in enumerate(devices):
            if int(d.get("max_input_channels", 0) or 0) > 0 and i not in candidates:
                candidates.append(i)
        for i in candidates:
            if _can_open_input(i):
                _input_device = i
                _input_checked = True
                log.info("Microfone selecionado: %s (%s)", i, devices[i].get("name"))
                return _input_device
    except Exception:  # noqa: BLE001
        pass
    # nao guarda falha: se o mic for plugado/ativado depois, a proxima chamada tenta de novo
    _input_device = None
    return None


def mic_info() -> dict:
    """Diagnostico simples do microfone para `sexta mic-test` e `sexta doctor`."""
    device = find_input_device()
    name = ""
    if device is not None:
        try:
            import sounddevice as sd

            name = str(sd.query_devices(device).get("name", ""))
        except Exception:  # noqa: BLE001
            name = ""
    return {"available": device is not None, "device": device, "name": name}


def has_microphone() -> bool:
    """True se existir um microfone utilizavel."""
    return find_input_device() is not None


def listen_once(max_s: float = 12.0, silence_s: float = 0.9, start_timeout_s: float = 6.0) -> np.ndarray:
    """Grava do microfone com corte por silencio. Devolve float32 mono 16 kHz."""
    import sounddevice as sd

    device = find_input_device()
    if device is None:
        raise RuntimeError("Nenhum microfone disponivel ou acessivel no momento.")
    block = 1024
    q: queue.Queue = queue.Queue()
    collected: list[np.ndarray] = []
    pre: list[np.ndarray] = []
    started = False
    quiet = 0
    noise = 4.0
    noise_ready = False
    skip = 9  # ~0.58 s: descarta o estalo/transiente ao abrir o stream

    def cb(indata, _frames, _time, _status):
        q.put(indata[:, 0].copy())

    with sd.InputStream(
        samplerate=SR, channels=1, dtype="float32", blocksize=block, callback=cb, device=device
    ):
        total = 0.0
        waited = 0.0
        peak = 0.0
        while total < max_s:
            chunk = q.get()
            if skip > 0:
                skip -= 1
                continue
            rms = float(np.sqrt(np.mean(chunk**2))) * 32768
            if not started:
                if not noise_ready:
                    noise = max(rms, 4.0)
                    noise_ready = True
                need = max(noise * 3.2, 42.0)
                waited += len(chunk) / SR
                pre.append(chunk)
                del pre[:-16]  # ~1.0 s antes do gatilho (nao corta o inicio da palavra)
                if rms > need:
                    started = True
                    log.info("Voz detectada: rms %.1f (limiar %.1f)", rms, need)
                elif waited > start_timeout_s:
                    break
                else:
                    noise = noise * 0.97 + rms * 0.03
                    continue
            collected.append(chunk)
            peak = max(peak, rms)
            total += len(chunk) / SR
            quiet = quiet + 1 if rms < max(noise * 1.8, 20.0) else 0
            if quiet * len(chunk) / SR >= silence_s and total > 0.5:
                break
    log.info("Gravado %.1fs, pico %.0f, ruido %.0f", total, peak, noise)
    if not collected:
        return np.zeros(0, dtype=np.float32)
    audio = np.concatenate([*pre, *collected]).astype(np.float32)
    return np.concatenate([audio, np.zeros(SR // 4, dtype=np.float32)])  # cauda


def listen_sentence() -> str:
    return transcribe(listen_once(silence_s=0.55))
