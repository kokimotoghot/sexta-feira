"""Linha de comando da Sexta-Feira.

    sexta ask "que horas sao?"     pergunta uma vez e sai
    sexta chat                     conversa no terminal
    sexta listen                   escuta uma frase do microfone e responde
    sexta say "ola, senhor"        testa a voz local
    sexta serve                    sobe o painel web + API (porta 8100)
    sexta desktop                  orbe flutuante + bandeja + voz
    sexta telegram                 bot do Telegram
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

from . import NAME, __version__, brain, config, memory, tools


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
    print(f"Token da API: {'configurado' if config.API_TOKEN else 'nao (API local aberta)'}")
    print(f"Webhook: {'configurado' if config.WEBHOOK_URL else 'nao configurado'}")
    print(f"Telegram: {'configurado' if config.TELEGRAM_TOKEN else 'nao configurado'}")
    print(f"Acoes destrutivas liberadas: {'sim' if config.ALLOW_DANGEROUS else 'nao'}")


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
