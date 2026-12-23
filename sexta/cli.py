"""Linha de comando da Sexta-Feira.

    sexta ask "que horas sao?"     pergunta uma vez e sai
    sexta chat                     conversa no terminal
    sexta listen                   escuta uma frase do microfone e responde
    sexta mic-test [--loopback]    testa microfone, nivel do audio e transcricao
    sexta say "ola, senhor"        testa a voz local
    sexta serve                    sobe o painel web + API (porta 8100)
    sexta desktop                  orbe flutuante + bandeja + voz
    sexta telegram                 bot do Telegram
    sexta notify-test "texto"      testa notificacoes (toast, ntfy, Discord, webhook)
    sexta token [--rotate]         gera/mostra o token da API e salva no .env
    sexta autostart on|off|status  inicia junto com o Windows/sessao
    sexta doctor                   diagnostico do ambiente
    sexta voice-download           baixa a voz masculina local (Piper)
    sexta browser-install          instala o Chromium do Playwright
    sexta tools                    lista as ferramentas
    sexta remember "texto"         guarda um fato na memoria
"""

from __future__ import annotations

import argparse
import subprocess
import sys

from . import NAME, __version__, brain, config, integrations, memory, tools


def _utf8() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass


def cmd_ask(args: argparse.Namespace) -> None:
    from . import agents

    text = " ".join(args.text).strip()
    try:
        reply = agents.converse(text, session=args.session)
    except Exception as exc:  # noqa: BLE001
        print(f"Erro: {exc}")
        raise SystemExit(1) from None
    print(reply)
    if args.speak:
        from . import voice

        voice.speak(reply)


def cmd_chat(args: argparse.Namespace) -> None:
    from . import agents

    print(f"{NAME} {__version__} — digite sua mensagem (/sair para terminar, /memoria para ver fatos)")
    while True:
        try:
            text = input("\nVoce: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAte logo, senhor.")
            break
        if not text:
            continue
        if text.lower() in ("/sair", "/exit", "/quit"):
            print("Ate logo, senhor.")
            break
        if text.lower() == "/memoria":
            print(memory.recall(""))
            continue
        try:
            reply = agents.converse(text, session=args.session)
        except Exception as exc:  # noqa: BLE001
            print(f"Erro: {exc}")
            continue
        print(f"\n{NAME}: {reply}")


def cmd_listen(args: argparse.Namespace) -> None:
    from . import agents, voice

    print("Ouvindo... fale agora.")
    try:
        text = voice.listen_sentence()
    except Exception as exc:  # noqa: BLE001
        print(f"Nao consegui usar o microfone: {exc}")
        raise SystemExit(1) from None
    if not text:
        print("Nao entendi nada.")
        return
    print(f"Voce: {text}")
    try:
        reply = agents.converse(text, session="voz")
    except Exception as exc:  # noqa: BLE001
        print(f"Erro: {exc}")
        return
    print(f"{NAME}: {reply}")
    try:
        voice.speak(reply)
    except Exception as exc:  # noqa: BLE001
        print(f"(falha ao falar: {exc})")


def cmd_say(args: argparse.Namespace) -> None:
    from . import voice

    try:
        voice.speak(" ".join(args.text) or "Ola, senhor. Sexta-Feira a disposicao.")
    except Exception as exc:  # noqa: BLE001
        print(f"Falha ao falar: {exc}")
        raise SystemExit(1) from None


def cmd_mic_test(args: argparse.Namespace) -> None:
    """Testa microfone, nivel capturado, transcricao e palavra de ativacao."""
    import re
    import threading
    import time

    import numpy as np

    from . import voice

    info = voice.mic_info()
    if not info["available"]:
        print(
            "Nenhum microfone utilizavel encontrado.\n"
            "Verifique se ha um microfone plugado/ativo e se o Windows permite acesso ao microfone "
            "(Configuracoes > Privacidade e seguranca > Microfone)."
        )
        raise SystemExit(1)
    print(f"Microfone: {info['name']} (dispositivo {info['device']})")

    if args.loopback:
        phrase = "Sexta, que horas sao?"
        try:
            audio = voice.synth(phrase)
        except Exception as exc:  # noqa: BLE001
            print(f"Falha ao gerar a voz local: {exc}")
            raise SystemExit(1) from None
        result: dict = {}

        def record() -> None:
            try:
                result["audio"] = voice.listen_once(max_s=6.0, silence_s=0.8, start_timeout_s=5.0)
            except Exception as exc:  # noqa: BLE001
                result["error"] = str(exc)

        t = threading.Thread(target=record, daemon=True)
        t.start()
        time.sleep(0.7)
        print(f"Tocando pelo alto-falante: \"{phrase}\"")
        try:
            voice.play(audio)
        except Exception as exc:  # noqa: BLE001
            print(f"(falha ao tocar: {exc})")
        t.join(timeout=12)
        if "error" in result:
            print(f"Erro ao gravar: {result['error']}")
            raise SystemExit(1)
        cap = result.get("audio")
        if cap is None or not len(cap):
            print("Nao capturei o audio do alto-falante (verifique saida de som/volume).")
            raise SystemExit(1)
        rms = float(np.sqrt(np.mean(cap**2))) * 32768
        peak = float(np.max(np.abs(cap))) * 32768
        print(f"Audio capturado: {len(cap) / voice.SR:.2f}s, rms {rms:.0f}, pico {peak:.0f}")
        text = voice.transcribe(cap)
        print(f"Transcricao: {text!r}")
        if re.search(r"\b(sexta|sesta|friday|fridei)", text, re.I):
            print("Palavra de ativacao detectada: SIM")
        else:
            print("Palavra de ativacao detectada: nao (tente perto do microfone ou use --loopback de novo).")
        return

    print(f"Fale agora, senhor... (gravando ate {args.seconds:.0f}s)")
    try:
        audio = voice.listen_once(max_s=args.seconds, silence_s=0.9, start_timeout_s=args.seconds)
    except Exception as exc:  # noqa: BLE001
        print(f"Erro ao gravar: {exc}")
        raise SystemExit(1) from None
    if not len(audio):
        print("Nao detectei fala. Tente de novo mais perto do microfone ou rode: sexta mic-test --loopback")
        raise SystemExit(1)
    rms = float(np.sqrt(np.mean(audio**2))) * 32768
    peak = float(np.max(np.abs(audio))) * 32768
    print(f"Audio capturado: {len(audio) / voice.SR:.2f}s, rms {rms:.0f}, pico {peak:.0f}")
    text = voice.transcribe(audio)
    print(f"Transcricao: {text!r}" if text else "Transcricao: (nada reconhecido)")
    if text and re.search(r"\b(sexta|sesta|friday|fridei)", text, re.I):
        print("Palavra de ativacao detectada: SIM")


def cmd_notify_test(args: argparse.Namespace) -> None:
    from . import notify

    msg = " ".join(args.text).strip() or "Teste de notificacao da Sexta-Feira, senhor."
    print(notify.notify("Sexta-Feira — teste", msg, event="notify"))


def cmd_audio_devices(_args: argparse.Namespace) -> None:
    from . import voice

    try:
        import sounddevice as sd

        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
    except Exception as exc:  # noqa: BLE001
        print(f"Falha ao listar dispositivos de audio: {exc}")
        return
    try:
        default_in, default_out = sd.default.device
    except Exception:  # noqa: BLE001
        default_in, default_out = -1, -1
    mic = voice.mic_info()
    out = voice.output_info()
    print(f"Entrada em uso: {mic['device']} - {mic['name']}" if mic["available"] else "Entrada em uso: nenhuma")
    print(f"Saida em uso:   {out['device']} - {out['name']}" if out["device"] is not None else "Saida em uso: nenhuma")
    print("\nDispositivos (indice | api | in/out | nome):")
    for i, d in enumerate(devices):
        ins, outs = int(d.get("max_input_channels", 0) or 0), int(d.get("max_output_channels", 0) or 0)
        if ins <= 0 and outs <= 0:
            continue
        marks = []
        if i == default_in or i == default_out:
            marks.append("padrao")
        if i == mic["device"]:
            marks.append("microfone")
        if i == out["device"]:
            marks.append("voz")
        api = str(hostapis[int(d.get("hostapi", 0))].get("name", "?")).replace("Windows ", "")
        mark = f" [{', '.join(marks)}]" if marks else ""
        print(f"  {i:2} | {api:16} | in {ins} out {outs} | {d.get('name', '?')}{mark}")
    print("\nPara trocar a saida da voz, coloque no .env: SEXTA_OUTPUT_DEVICE=<indice ou parte do nome>")


def cmd_token(args: argparse.Namespace) -> None:
    import re
    import secrets

    env_path = config.HOME / ".env"
    existing = config.API_TOKEN
    if existing and not args.rotate:
        token = existing
        print(f"Token atual: {token}")
    else:
        token = secrets.token_urlsafe(24)
        text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
        line = f"SEXTA_API_TOKEN={token}"
        if re.search(r"(?m)^SEXTA_API_TOKEN=.*$", text):
            text = re.sub(r"(?m)^SEXTA_API_TOKEN=.*$", line, text)
        else:
            text = (text.rstrip() + "\n" if text.strip() else "") + line + "\n"
        env_path.parent.mkdir(parents=True, exist_ok=True)
        env_path.write_text(text, encoding="utf-8")
        print(f"Token da API gerado e salvo em {env_path}:")
        print(token)
    print("Use no header X-API-Key (ou Authorization: Bearer <token>) e reinicie serve/desktop.")


def cmd_autostart(args: argparse.Namespace) -> None:
    from . import autostart

    action = args.action
    if action == "on":
        print(autostart.enable())
    elif action == "off":
        print(autostart.disable())
    else:
        print(autostart.status_text())


def cmd_voice_download(_args: argparse.Namespace) -> None:
    from . import voice

    try:
        voice.ensure_voice()
    except Exception as exc:  # noqa: BLE001
        print(f"Falha ao baixar a voz: {exc}")
        raise SystemExit(1) from None
    print(f"Voz local pronta em: {config.DATA / 'voices' / (config.PIPER_VOICE + '.onnx')}")


def cmd_browser_install(_args: argparse.Namespace) -> None:
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("Playwright nao instalado. Instale a versao completa: extra [full] / [browser].")
        raise SystemExit(1) from None
    code = subprocess.call([sys.executable, "-m", "playwright", "install", "chromium"])
    raise SystemExit(code)


def cmd_tools(_args: argparse.Namespace) -> None:
    for name, spec in tools.TOOLS.items():
        print(f"{name:18} {spec['desc']}")


def cmd_doctor(_args: argparse.Namespace) -> None:
    print(f"{NAME} {__version__}")
    print(f"Pasta de dados: {config.DATA}")
    print(f".env: {(config.HOME / '.env')} ({'ok' if (config.HOME / '.env').exists() else 'ausente'})")
    print(f"Provedor forcado: {config.PROVIDER}")
    print("\nProvedores:")
    for p in brain.provider_status():
        mark = "OK " if p["configured"] else "-- "
        print(f"  {mark}{p['name']:11} {p['model']}  ({p['detail']})")
    print(f"\nFerramentas: {len(tools.TOOLS)}")
    voice_file = config.DATA / "voices" / f"{config.PIPER_VOICE}.onnx"
    print(f"Voz local Piper: {'ok' if voice_file.exists() else 'ausente (rode: sexta voice-download)'}")
    try:
        from . import voice

        mic = voice.mic_info()
        print(f"Microfone: {mic['name']} (dispositivo {mic['device']})" if mic["available"] else "Microfone: nao encontrado (teste com: sexta mic-test)")
        out = voice.output_info()
        print(f"Saida de voz: {out['name']} (dispositivo {out['device']})" if out["device"] is not None else f"Saida de voz: nenhuma (SEXTA_OUTPUT_DEVICE={config.OUTPUT_DEVICE or 'padrao'})")
    except Exception as exc:  # noqa: BLE001
        print(f"Audio: erro ao checar ({exc})")
    print(f"Token da API: {'configurado' if config.API_TOKEN else 'nao (API local aberta)'}")
    print(f"Acoes destrutivas liberadas: {'sim' if config.ALLOW_DANGEROUS else 'nao'}")
    st = integrations.status()
    print("\nIntegracoes gratuitas:")
    print(f"  Webhook saida: {'configurado' if st['webhook'] else 'nao configurado (SEXTA_WEBHOOK_URL)'}")
    print(f"  Telegram: {'configurado' if st['telegram'] else 'nao configurado'}")
    print(f"  ntfy (celular): {'configurado' if st['ntfy'] else 'nao configurado (SEXTA_NTFY_TOPIC)'}")
    print(f"  Discord: {'configurado' if st['discord'] else 'nao configurado (SEXTA_DISCORD_WEBHOOK_URL)'}")
    print(f"  Clima (Open-Meteo): pronto, cidade: {st['city']}")
    print(f"  Agenda .ics: {st['calendar']} configurada(s)" if st["calendar"] else "  Agenda .ics: nao configurada (SEXTA_CALENDAR_ICS_URL)")
    print(f"  Home Assistant: {'configurado' if st['home_assistant'] else 'nao configurado'}")
    print(f"  Notas: {st['notes_dir']}")
    try:
        from . import autostart

        first = autostart.status_text().splitlines()[0]
        print(f"  Autostart: {first.lower()}")
    except Exception:  # noqa: BLE001
        pass


def cmd_remember(args: argparse.Namespace) -> None:
    print(memory.remember(" ".join(args.text), layer=args.layer, tags=args.tags))


def cmd_serve(_args: argparse.Namespace) -> None:
    from . import server

    server.main()


def cmd_desktop(_args: argparse.Namespace) -> None:
    from . import desktop

    desktop.main()


def cmd_telegram(_args: argparse.Namespace) -> None:
    from . import telegram_bot

    telegram_bot.main()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sexta", description=f"{NAME}: assistente pessoal estilo JARVIS")
    p.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("ask", help="pergunta uma vez e sai")
    a.add_argument("text", nargs="+")
    a.add_argument("--session", default="cli")
    a.add_argument("--speak", action="store_true", help="falar a resposta em voz alta")
    a.set_defaults(fn=cmd_ask)

    a = sub.add_parser("chat", help="conversa no terminal")
    a.add_argument("--session", default="cli")
    a.set_defaults(fn=cmd_chat)

    a = sub.add_parser("listen", help="escuta uma frase do microfone e responde")
    a.set_defaults(fn=cmd_listen)

    a = sub.add_parser("mic-test", help="testa o microfone, o nivel capturado e a transcricao")
    a.add_argument("--loopback", action="store_true", help="autoteste: toca uma frase e ouve pelo microfone")
    a.add_argument("--seconds", type=float, default=5.0, help="duracao maxima da gravacao")
    a.set_defaults(fn=cmd_mic_test)

    a = sub.add_parser("notify-test", help="testa notificacoes (toast, ntfy, Discord, webhook)")
    a.add_argument("text", nargs="*")
    a.set_defaults(fn=cmd_notify_test)

    a = sub.add_parser("audio-devices", help="lista microfones e saidas de audio do PC")
    a.set_defaults(fn=cmd_audio_devices)

    a = sub.add_parser("token", help="gera/mostra o token da API e salva no .env")
    a.add_argument("--rotate", action="store_true", help="forca um token novo")
    a.set_defaults(fn=cmd_token)

    a = sub.add_parser("autostart", help="inicia a Sexta junto com o Windows/sessao")
    a.add_argument("action", nargs="?", default="status", choices=["on", "off", "status"])
    a.set_defaults(fn=cmd_autostart)

    a = sub.add_parser("say", help="fala um texto com a voz local")
    a.add_argument("text", nargs="*")
    a.set_defaults(fn=cmd_say)

    a = sub.add_parser("voice-download", help="baixa a voz masculina local (Piper)")
    a.set_defaults(fn=cmd_voice_download)

    a = sub.add_parser("browser-install", help="instala o Chromium do Playwright")
    a.set_defaults(fn=cmd_browser_install)

    a = sub.add_parser("tools", help="lista as ferramentas")
    a.set_defaults(fn=cmd_tools)

    a = sub.add_parser("doctor", help="diagnostico do ambiente")
    a.set_defaults(fn=cmd_doctor)

    a = sub.add_parser("remember", help="guarda um fato na memoria")
    a.add_argument("text", nargs="+")
    a.add_argument("--layer", default="fato")
    a.add_argument("--tags", default="")
    a.set_defaults(fn=cmd_remember)

    a = sub.add_parser("serve", help="sobe o painel web + API")
    a.set_defaults(fn=cmd_serve)

    a = sub.add_parser("desktop", help="orbe flutuante + bandeja + voz")
    a.set_defaults(fn=cmd_desktop)

    a = sub.add_parser("telegram", help="bot do Telegram")
    a.set_defaults(fn=cmd_telegram)

    return p


def main(argv: list[str] | None = None) -> None:
    _utf8()
    args = build_parser().parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
