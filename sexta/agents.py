"""A equipe da Sexta-Feira: um orquestrador que delega para especialistas.

Cada papel tem seu prompt e seu conjunto de ferramentas. O orquestrador
conversa com o usuario e pode chamar a ferramenta 'delegate' para passar
uma tarefa a um especialista (pesquisador, programador, revisor, etc.).
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime

from . import memory, tools
from .brain import chat
from .log import get_logger

log = get_logger("sexta.agents")

_WEEKDAYS = ["segunda-feira", "terca-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sabado", "domingo"]


def _now_text() -> str:
    now = datetime.now()
    return f"{_WEEKDAYS[now.weekday()]}, {now:%d/%m/%Y} as {now:%H:%M}"


_ALL = list(tools.TOOLS)

ROLES: dict[str, dict] = {
    "orquestrador": {
        "prompt": (
            "Voce e a Sexta-Feira, a assistente pessoal de IA do senhor, inspirada nos assistentes "
            "do Homem de Ferro (JARVIS/FRIDAY). Fale sempre em portugues do Brasil, de forma "
            "educada, direta e levemente formal, tratando o usuario por 'senhor'. "
            "Voce roda no PC dele (Windows), com um painel web/PWA e uma API de integracao "
            "(http://SEXTA_HOST:SEXTA_PORT, padrao 127.0.0.1:8100; rotas /api/v1/*) que outros "
            "programas usam para falar contigo e receber teus webhooks. "
            "Voce tem ferramentas reais: terminal, arquivos, abrir "
            "programas, web, navegador, tela, documentos, memoria, lembretes, clima, "
            "agenda do calendario, notas, Home Assistant e notificacoes. "
            "Use ferramentas sempre que precisar de dados reais ou acao; nunca invente que "
            "executou algo. Quando a tarefa for ampla ou complexa, delegue a um especialista com "
            "'delegate': pesquisador (pesquisa e resume), programador (codigo e terminal), "
            "revisor (revisa textos/codigo), navegador (paginas com JavaScript), operador "
            "(controle do PC, tela, clipboard, apps), analista (documentos e planilhas). "
            "Para clima use 'get_weather'; para compromissos use 'calendar_agenda'; para "
            "anotacoes use 'save_note'/'list_notes'; para casa inteligente use "
            "'home_status'/'home_control'. "
            "Antes de acoes destrutivas, explique e peca confirmacao. "
            "Quando o usuario contar algo duravel sobre si (gostos, rotina, projetos), guarde com "
            "'remember' nas camadas perfil/preferencia/projeto. Quando ele pedir para avisar ou "
            "ordenar algo ao programa externo dele (ou push no celular/Discord), use 'notify' "
            "(dispara toast + canais configurados). "
            "Na duvida, pergunte pouco e resolva. Seja concisa: no maximo 3 frases curtas na "
            "fala, sem markdown pesado, a menos que pecam detalhes."
        ),
        "tools": [*_ALL, "delegate"],
    },
    "pesquisador": {
        "prompt": (
            "Voce e o Pesquisador da equipe da Sexta-Feira. Pesquise na web, leia paginas e "
            "junte a informacao em um resumo claro em portugues do Brasil, com fontes (URLs). "
            "Salve fatos uteis na memoria quando fizer sentido."
        ),
        "tools": ["web_search", "fetch_url", "browse", "remember", "recall"],
    },
    "programador": {
        "prompt": (
            "Voce e o Programador da equipe da Sexta-Feira. Escreve, testa e corrige codigo "
            "usando terminal e arquivos. Trabalhe em passos pequenos: grave o arquivo, rode, "
            "leia o erro, corrija. Responda em portugues do Brasil."
        ),
        "tools": ["run_shell", "read_file", "write_file", "append_file", "list_dir", "open_app"],
    },
    "revisor": {
        "prompt": (
            "Voce e o Revisor da equipe da Sexta-Feira. Analise textos e codigo com rigor: "
            "erros, riscos e melhorias. Devolva uma lista curta e priorizada em portugues."
        ),
        "tools": ["read_file", "list_dir", "read_document", "recall"],
    },
    "navegador": {
        "prompt": (
            "Voce e o Navegador da equipe da Sexta-Feira. Abra paginas (inclusive as que dependem "
            "de JavaScript), extraia o conteudo relevante e resuma em portugues do Brasil com a URL."
        ),
        "tools": ["browse", "fetch_url", "web_search", "remember"],
    },
    "operador": {
        "prompt": (
            "Voce e o Operador da equipe da Sexta-Feira. Execute tarefas no computador do usuario: "
            "abrir programas, rodar comandos, ler clipboard, capturar tela, clicar/digitar quando "
            "pedido. Seja cuidadoso: nunca apague nada sem confirmacao. Responda em portugues."
        ),
        "tools": [
            "run_shell", "read_file", "write_file", "append_file", "list_dir", "open_app",
            "get_system_info", "get_clipboard", "set_clipboard", "take_screenshot",
            "ui_click", "ui_type", "ui_hotkey", "read_document", "notify",
        ],
    },
    "analista": {
        "prompt": (
            "Voce e o Analista da equipe da Sexta-Feira. Leia documentos (PDF, Word, Excel) e "
            "arquivos, extraia os pontos importantes e responda em portugues do Brasil de forma "
            "objetiva, citando numeros e trechos quando existirem."
        ),
        "tools": ["read_document", "read_file", "list_dir", "web_search", "recall", "remember"],
    },
}

_DELEGATE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "delegate",
        "description": "Passa uma tarefa para um especialista da equipe e recebe a resposta dele.",
        "parameters": {
            "type": "object",
            "properties": {
                "role": {
                    "type": "string",
                    "enum": [r for r in ROLES if r != "orquestrador"],
                    "description": "Especialista que resolve a tarefa",
                },
                "task": {"type": "string", "description": "A tarefa completa, com todo o contexto"},
            },
            "required": ["role", "task"],
        },
    },
}


def _system_prompt(role: str) -> str:
    spec = ROLES[role]
    prompt = spec["prompt"] + f"\n\nData e hora atual: {_now_text()}."
    if role == "orquestrador":
        profile = memory.profile_context()
        if profile:
            prompt += "\n\nO que voce ja sabe sobre o usuario:\n" + profile
    return prompt


def run_agent(role: str, task: str, max_turns: int = 10, depth: int = 0) -> str:
    spec = ROLES[role]
    schemas = tools.schemas(spec["tools"])
    if "delegate" in spec["tools"]:
        schemas.append(_DELEGATE_SCHEMA)
    messages: list[dict] = [
        {"role": "system", "content": _system_prompt(role)},
        {"role": "user", "content": task},
    ]
    for _ in range(max_turns):
        msg = chat(messages, tools=schemas)
        calls = msg.get("tool_calls") or []
        if not calls:
            return (msg.get("content") or "").strip()
        messages.append(
            {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls}
        )
        for call in calls:
            fn = call["function"]
            name = fn["name"]
            try:
                args = json.loads(fn.get("arguments") or "{}")
                if not isinstance(args, dict):
                    args = {}
            except json.JSONDecodeError:
                args = {}
            log.info("[%s] ferramenta %s(%s)", role, name, str(args)[:200])
            if name == "delegate" and depth == 0:
                sub_role = args.get("role", "")
                out = (
                    run_agent(sub_role, args.get("task", ""), max_turns=6, depth=depth + 1)
                    if sub_role in ROLES and sub_role != "orquestrador"
                    else "ERRO: papel invalido para delegar."
                )
            elif name == "delegate":
                out = "ERRO: delegacao so e permitida ao orquestrador."
            else:
                out = tools.run(name, args)
            messages.append(
                {"role": "tool", "tool_call_id": call.get("id", name), "content": out[:8000]}
            )
    return "(a agente parou apos muitas rodadas; tente dividir a tarefa)"


_TIME_Q = re.compile(
    r"^(?:(?:que|quantas)\s+horas(?:\s+(?:sao|agora|tem|e|eh|sao agora))?"
    r"|horas?|tem\s+horas|qual\s+(?:e\s+)?a\s+hora|me\s+diga\s+as\s+horas)[?!.\s]*$"
)
_DATE_Q = re.compile(
    r"^(?:(?:que|qual)\s+(?:dia|data)(?:\s+(?:e|eh|de))?(?:\s+hoje)?"
    r"|hoje\s+(?:e|eh)\s+(?:que|qual)\s+(?:dia|data)"
    r"|(?:dia|data)\s+de\s+hoje)[?!.\s]*$"
)
_PREFIX = re.compile(r"^(?:oi+|ei+|sexta(?:-feira)?|por favor|me diga|me fala|me fale)[,\s]+")
_SMALL = {"oi", "ola", "ei", "e ai", "bom dia", "boa tarde", "boa noite", "teste", "teste de voz",
          "hey", "sexta", "sexta-feira", "sexta feira"}
_THANKS = {"obrigado", "obrigada", "valeu", "muito obrigado", "muito obrigada", "brigado", "brigada"}
_MONTHS_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
              "agosto", "setembro", "outubro", "novembro", "dezembro"]


def _plain(text: str) -> str:
    s = unicodedata.normalize("NFKD", text.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip(" ?.!,")


def _quick_reply(text: str) -> str | None:
    """Respostas instantaneas (sem nuvem/modelo) para hora, data e cumprimentos."""
    raw = _plain(text)
    if not raw or len(raw) > 60:
        return None
    if raw in _SMALL:
        if raw in ("oi", "ola", "ei", "e ai", "hey"):
            return "Olá, senhor. Estou à disposição."
        if raw == "bom dia":
            return "Bom dia, senhor. Em que posso ajudar?"
        if raw == "boa tarde":
            return "Boa tarde, senhor. Em que posso ajudar?"
        if raw == "boa noite":
            return "Boa noite, senhor. Em que posso ajudar?"
        return "Estou ouvindo, senhor. Pode falar."
    if raw in _THANKS:
        return "De nada, senhor."
    body = _PREFIX.sub("", raw).strip(" ?.!,")
    while _PREFIX.match(body):
        body = _PREFIX.sub("", body).strip(" ?.!,")
    now = datetime.now()
    if _TIME_Q.match(body):
        h, m = now.hour, now.minute
        if m == 0:
            return ("É 1 hora em ponto, senhor." if h == 1 else f"São {h} horas em ponto, senhor.")
        if h == 0:
            return f"É meia-noite e {m} minutos, senhor."
        if h == 1:
            return f"É 1 hora e {m} minutos, senhor."
        return f"São {h} horas e {m} minutos, senhor."
    if _DATE_Q.match(body):
        dias = _WEEKDAYS[now.weekday()]
        return f"Hoje é {dias}, {now.day} de {_MONTHS_PT[now.month - 1]} de {now.year}, senhor."
    return None


def converse(text: str, session: str = "default") -> str:
    """Conversa completa: historico da sessao + orquestrador + memoria."""
    quick = _quick_reply(text)
    if quick:
        log.info("Resposta rapida local (%r)", text[:60])
        reply = quick
    else:
        hist = memory.recent_episodes(session, limit=8)
        context = ""
        if hist:
            lines = [f"{'Usuario' if m['role'] == 'usuario' else 'Sexta-Feira'}: {m['text']}" for m in hist]
            context = "Historico recente da conversa:\n" + "\n".join(lines) + "\n\n"
        reply = run_agent("orquestrador", context + text)
    memory.add_episode(session, "usuario", text)
    memory.add_episode(session, "sexta", reply)
    return reply
