# Sexta-Feira

> Assistente pessoal de IA estilo JARVIS/FRIDAY, híbrido (nuvem + local), com voz masculina em português do Brasil, ferramentas reais no PC, memória de longo prazo e uma ponte para integrar com os seus outros programas.

**Sexta-Feira** é um agente que você chama (por voz ou texto) e que resolve: pesquisa na web, mexe em arquivos, roda comandos, abre programas, lê documentos, usa o navegador, captura a tela, lembra de fatos, agenda lembretes, avisa no Windows e conversa com o seu outro software. O cérebro principal fica na nuvem (NVIDIA NIM, grátis) com fallback automático para outros provedores e para um modelo local via Ollama.

---

## Recursos

- **Cérebro com fallback**: NVIDIA NIM (principal, grátis) → OpenRouter → Gemini → Ollama local. Se a nuvem falhar, ela não fica muda.
- **Voz**: escuta local com `faster-whisper`; **toda resposta é falada em voz alta** com a voz masculina local do `Piper` (`pt_BR-faber-medium`), em frases encadeadas (começa a falar antes de sintetizar tudo). No painel web o áudio também é local e automático; `Edge TTS` (`pt-BR-AntonioNeural`) fica como reserva/Telegram.
- **Resposta rápida**: hora, data, cumprimentos e agradecimentos são respondidos na hora, sem nuvem; o raciocínio dos modelos vem desligado por padrão e os modelos de voz já são pré-carregados ao abrir o desktop.
- **Palavra de ativação**: diga **"Sexta"** ou **"Sexta-Feira"** — sem tocar em nada.
- **Orbe flutuante** no desktop (arrastável, sempre no topo; **clique no orbe para falar sem dizer "Sexta"**) + ícone na bandeja + legenda em pílula escura. As cores indicam o estado: carmim (ociosa), ciano (ouvindo), violeta (pensando) e âmbar (falando).
- **Equipe de especialistas**: orquestrador delega para pesquisador, programador, revisor, navegador, operador e analista.
- **Ferramentas reais** (30+): terminal PowerShell, leitura/gravação de arquivos, abrir apps/URLs, busca web, leitura de páginas, navegador real (Playwright), PDF/Word/Excel, área de transferência, screenshot, mouse/teclado, memória, lembretes, clima, agenda, notas, casa inteligente e notificações.
- **Integrações grátis** (todas opcionais): push no celular com **ntfy.sh**, **Discord** (webhook), clima **Open-Meteo** (sem chave), agenda **.ics** (Google Agenda/Outlook/Nextcloud), **Home Assistant** e notas markdown (inclusive cofre **Obsidian**).
- **Menu de configurações** no **desktop** (ícone da bandeja → *Configurações...* ou **botão direito no orbe**) e no **painel web** (engrenagem no canto ou `/settings`): voz e microfone, cérebro, integrações e sistema. Salva no `.env` mantendo comentários, mascara chaves/tokens e aplica na hora o que não exige reiniciar.
- **Voz sob controle**: `sexta mic-test` testa microfone, nível e transcrição; `sexta audio-devices` lista as saídas de som e `SEXTA_OUTPUT_DEVICE` escolhe onde a voz toca.
- **Utilitários**: `sexta token` gera o token da API, `sexta autostart on/off` inicia o desktop junto com o Windows, `sexta notify-test` testa todos os canais de aviso de uma vez.
- **Memória em camadas** em SQLite: perfil, preferências, fatos, projetos, histórico de conversa e lembretes.
- **Lembretes e proatividade**: agendador em segundo plano dispara toast no Windows + webhook.
- **Painel web/PWA**: conversa por voz no navegador, instalável no celular (quando exposta com HTTPS).
- **Ponte de integração**: API REST autenticada + webhook de saída para o seu outro programa (inclusive um app no Vercel).
- **Bot do Telegram** opcional para controlar a Sexta de qualquer lugar (com lista de chats autorizados).
- **Segurança**: comandos destrutivos bloqueados por padrão, token de API, tokens nunca vão para o Git.

---

## Instalação rápida (Windows)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -ApiKey "SUA_CHAVE_NVIDIA"
```

Com cérebro local (Ollama + `qwen3.5:2b`, ~2 GB):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -ApiKey "SUA_CHAVE_NVIDIA" -WithOllama
```

O script instala o `uv`, instala a Sexta-Feira como ferramenta global (com extras), cria `~/.sexta/.env`, baixa a voz local e (opcional) o Ollama.

### Instalação manual (qualquer sistema)

```bash
# 1. uv (se ainda não tiver): https://docs.astral.sh/uv/
# 2. Instale com os extras completos
uv tool install --force "sexta-feira[full] @ git+https://github.com/kokimotoghot/sexta-feira.git"

# 3. Configure
mkdir -p ~/.sexta
cp .env.example ~/.sexta/.env    # edite e coloque NVIDIA_API_KEY=...
sexta voice-download
```

Sua chave grátis da NVIDIA: <https://build.nvidia.com> (Developer Program / API key `nvapi-...`).

---

## Uso

```bash
sexta ask "pesquise as noticias de hoje e me resuma"   # uma pergunta e sai
sexta chat                                              # conversa no terminal
sexta listen                                            # fala uma frase no microfone
sexta mic-test                                          # testa microfone, nível de áudio e transcrição
sexta mic-test --loopback                               # autoteste: toca uma frase e tenta ouvi-la pelo mic
sexta audio-devices                                     # lista microfones e saídas de som do PC
sexta say "Bom dia, senhor."                            # testa a voz local
sexta notify-test "Teste do senhor"                     # testa toast + ntfy + Discord + webhook
sexta token [--rotate]                                  # gera/mostra o token da API e salva no ~/.sexta/.env
sexta autostart on|off|status                           # inicia a Sexta junto com o Windows/sessão
sexta serve                                             # painel web + API em http://127.0.0.1:8100
sexta desktop                                           # orbe flutuante + bandeja + voz + painel
sexta telegram                                          # bot do Telegram
sexta doctor                                            # diagnóstico de provedores, voz, mic e integrações
sexta tools                                             # lista ferramentas
sexta remember "Gosto de café sem açúcar" --layer preferencia
sexta browser-install                                   # baixa o Chromium do Playwright
```

No **desktop**: diga *"Sexta, que horas são?"*, *"Sexta, abra o bloco de notas"*, *"Sexta, pesquise X e salve em um arquivo"*, *"Sexta, me lembre em 20 minutos de tirar o café"*, *"Sexta, qual a previsão do tempo?"*. Se nenhum microfone acessível for encontrado, o orbe abre mesmo assim em modo texto/painel e avisa na legenda.

> **Dica de voz:** se a sua saída padrão for fones de ouvido, a Sexta fala neles; para ouvir em outro aparelho, rode `sexta audio-devices` e defina `SEXTA_OUTPUT_DEVICE=<índice ou parte do nome>` no `.env` (ex.: `SEXTA_OUTPUT_DEVICE=Alto-falantes`). No primeiro uso o Windows pode pedir permissão de microfone — aceite em *Configurações > Privacidade e segurança > Microfone*. O `mic-test --loopback` só capta se o som sair por um alto-falante audível pelo microfone.

No **painel web** (`sexta serve`): abra <http://127.0.0.1:8100> — clique na orbe ou no microfone, ou digite. Funciona como PWA no celular quando o painel estiver acessível em HTTPS. Clique na **engrenagem** (ou abra `/settings`) para configurar tudo pelo navegador, inclusive testar a voz no computador e as notificações.

No **desktop**, clique com o **botão direito no orbe** (ou use o ícone da bandeja → *Configurações...*) para abrir a janela de configurações com abas de voz, cérebro, integrações e sistema. Se o senhor definir `SEXTA_API_TOKEN` (com `sexta token`), o painel web pede o token na tela de configurações — informe-o no campo *Token da API*.

---

## Configuração (`.env`)

Na raiz do repositório (modo desenvolvimento) ou em `~/.sexta/.env` (instalado).

| Variável | Para que serve |
|---|---|
| `NVIDIA_API_KEY` | Chave grátis da NVIDIA NIM (cérebro principal) |
| `SEXTA_MODEL` | Modelo NVIDIA (padrão `nvidia/nemotron-3.5-lightning-30b-a3b`) |
| `SEXTA_NVIDIA_REASONING` | Esforço de raciocínio da NVIDIA: `none` (padrão, resposta imediata), `low`, `medium`, `high` ou `auto` |
| `SEXTA_PROVIDER` | `auto` (padrão), `nvidia`, `openrouter`, `gemini` ou `ollama` |
| `OPENROUTER_API_KEY` / `SEXTA_OPENROUTER_MODEL` | Fallback opcional na OpenRouter (padrão `openrouter/free`) |
| `GEMINI_API_KEY` / `SEXTA_GEMINI_MODEL` | Fallback opcional no Google Gemini (endpoint compatível OpenAI) |
| `OLLAMA_HOST` / `SEXTA_OLLAMA_MODEL` | Cérebro local (padrão `http://127.0.0.1:11434`, `qwen3.5:2b`) |
| `SEXTA_OLLAMA_THINK` | `0` (padrão) respostas rápidas sem raciocínio do qwen3.5; `1` deixa pensar |
| `SEXTA_VOICE` | Voz Edge TTS masculina (padrão `pt-BR-AntonioNeural`) |
| `SEXTA_PIPER_VOICE` | Voz local masculina (padrão `pt_BR-faber-medium`) |
| `SEXTA_STT_MODEL` | Modelo Whisper local (`tiny`, `base`, `small`, `medium`) |
| `SEXTA_OUTPUT_DEVICE` | Saída de som da voz: índice ou parte do nome (`4`, `Alto-falantes`, `LG TV`); vazio = padrão do sistema |
| `SEXTA_INPUT_DEVICE` | Microfone para ouvir "Sexta": índice ou parte do nome; vazio = padrão do Windows |
| `SEXTA_HOST` / `SEXTA_PORT` | Endereço do painel/API (padrão `127.0.0.1:8100`) |
| `SEXTA_API_TOKEN` | Token exigido em `/api/v1/*` (envie em `X-API-Key`); gere com `sexta token` |
| `SEXTA_WEBHOOK_URL` | URL que a Sexta chama quando precisa avisar/ordenar outro programa |
| `SEXTA_NTFY_TOPIC` | Tópico secreto do ntfy.sh para push grátis no celular (sem conta) |
| `SEXTA_NTFY_URL` / `SEXTA_NTFY_TOKEN` | Servidor ntfy alternativo (padrão `https://ntfy.sh`) e token, se o tópico for protegido |
| `SEXTA_DISCORD_WEBHOOK_URL` | Webhook de um canal do Discord para avisos |
| `SEXTA_CITY` | Cidade padrão do clima (ex.: `São Paulo`); vazio = localiza por IP |
| `SEXTA_CALENDAR_ICS_URL` | URL `.ics` da sua agenda (Google Agenda etc.); várias separadas por vírgula |
| `SEXTA_HOME_ASSISTANT_URL` / `SEXTA_HOME_ASSISTANT_TOKEN` | Home Assistant na rede local + token de longa duração |
| `SEXTA_NOTES_DIR` | Pasta das notas markdown (padrão `data/notes`; pode apontar para um cofre Obsidian) |
| `SEXTA_TELEGRAM_TOKEN` | Token do bot (@BotFather) |
| `SEXTA_TELEGRAM_ALLOWED_IDS` | Chat IDs autorizados no bot (separe por vírgula) |
| `SEXTA_TELEGRAM_VOICE` | `1` para responder também por áudio no Telegram |
| `SEXTA_ALLOW_DANGEROUS` | `1` libera ações destrutivas (apagar arquivos, comandos perigosos) |
| `SEXTA_HOME` | Pasta de dados/config (padrão: raiz do repo ou `~/.sexta`) |

### Integrações gratuitas (ligar em 2 minutos)

Todas são opcionais, não têm custo e só ligam quando você define as variáveis no `.env`. Depois de editar, reinicie `sexta desktop`/`sexta serve` e rode `sexta notify-test "Teste"` para conferir.

- **ntfy.sh — push no celular**: instale o app *ntfy* (Android/iOS/Desktop), assine um tópico secreto só seu (ex.: `sexta-vinicius-7f3a9c`) e coloque `SEXTA_NTFY_TOPIC=sexta-vinicius-7f3a9c`. Sem cadastro e sem chave. Lembretes chegam com prioridade alta. Se usar um servidor próprio, ajuste `SEXTA_NTFY_URL` (e `SEXTA_NTFY_TOKEN` se protegido).
- **Discord**: no seu servidor, *Configurações do canal > Integrações > Webhooks > Novo webhook*, copie a URL e coloque em `SEXTA_DISCORD_WEBHOOK_URL`.
- **Clima (Open-Meteo)**: já vem pronto, sem chave. Defina `SEXTA_CITY=São Paulo` para não depender da localização por IP. Pergunte *"Sexta, como está o tempo?"*.
- **Agenda (.ics)**: no Google Agenda, *Configurações > seu calendário > Endereço secreto em formato iCal*, copie e coloque em `SEXTA_CALENDAR_ICS_URL` (aceita `webcal://` e várias URLs separadas por vírgula). Pergunte *"Sexta, qual minha agenda de hoje?"*.
- **Home Assistant** (open source, roda em casa): crie um *token de longa duração* no seu perfil, defina `SEXTA_HOME_ASSISTANT_URL=http://homeassistant.local:8123` e `SEXTA_HOME_ASSISTANT_TOKEN=...`. Pergunte *"Sexta, como está a casa?"* ou peça *"liga a luz da sala"*.
- **Notas markdown / Obsidian**: *"Sexta, anote que preciso renovar o passaporte"*. As notas ficam em `data/notes` (ou em `SEXTA_NOTES_DIR`, aponte para o seu cofre Obsidian).
- **Bot do Telegram**: crie um bot no `@BotFather`, defina `SEXTA_TELEGRAM_TOKEN`, converse com o bot, veja o seu chat ID em `getUpdates` e coloque em `SEXTA_TELEGRAM_ALLOWED_IDS`; rode `sexta telegram`.

### Microfone e voz (diagnóstico)

```bash
sexta doctor            # mostra provedores, microfone, saída de voz e integrações
sexta audio-devices     # lista microfones e saídas com índice (use no SEXTA_OUTPUT_DEVICE)
sexta mic-test          # fale algo: mostra duração, volume (rms/pico) e o que o Whisper entendeu
sexta mic-test --loopback   # autoteste: toca "Sexta, que horas são?" e tenta transcrever pelo mic
```

O reconhecimento ignora silêncio/ruído (não chama o Whisper à toa) e descarta trechos que o próprio modelo classifica como "sem fala", evitando o falso positivo de "Sexta" no silêncio. A palavra de ativação aceita *Sexta*, *Sexta-Feira* e variações fonéticas comuns (*Sesta*), além de *Friday*.

### Cérebro local (Ollama)

```bash
# instale em https://ollama.com e depois:
ollama pull qwen3.5:2b
```

Com a RTX 2050 (4 GB) o `qwen3.5:2b` roda bem e cobre comandos simples/offline. Tarefas pesadas continuam na nuvem. O fallback é automático: nuvem → … → Ollama.

---

## Ponte com o seu outro programa

A Sexta-Feira foi feita para conversar com qualquer outro software (um app web no Vercel, um bot, um script, um backend). A integração tem **dois sentidos**:

### 1) Seu programa → Sexta-Feira (API REST)

Se `SEXTA_API_TOKEN` estiver definido, envie o header `X-API-Key: <token>`. CORS está liberado para chamadas de navegador.

| Método | Rota | O que faz |
|---|---|---|
| `POST` | `/api/v1/command` | Manda um comando em linguagem natural: `{"text": "...", "session": "meu-app"}` → `{"ok": true, "reply": "..."}` |
| `POST` | `/api/v1/notify` | Pede para a Sexta avisar você: `{"title": "...", "message": "..."}` (toast + ntfy + Discord + webhook) |
| `POST` | `/api/v1/reminder` | Agenda lembrete: `{"text": "pagar boleto", "when": "2h"}` |
| `GET` | `/api/v1/reminders` | Lista lembretes pendentes |
| `DELETE` | `/api/v1/reminders/{id}` | Cancela lembrete |
| `POST` | `/api/v1/webhook-test` | Testa o envio para `SEXTA_WEBHOOK_URL` |
| `GET` | `/api/v1/status` | Provedores, ferramentas, papéis e integrações configuradas |
| `GET` | `/api/v1/settings` | Configurações atuais (chaves/tokens sempre mascarados) |
| `PUT` | `/api/v1/settings` | Salva e aplica configurações: `{"values": {...}, "clear": ["NVIDIA_API_KEY"]}` |
| `POST` | `/api/v1/settings/test-voice` | Toca uma frase de teste no computador (`{"device": "4"}` opcional) |
| `GET` | `/settings` | Tela de configurações do painel web |
| `GET` | `/health` | Status público simples |

Exemplo (PowerShell ou terminal):

```bash
curl -X POST http://127.0.0.1:8100/api/v1/command \
  -H "Content-Type: application/json" -H "X-API-Key: SEU_TOKEN" \
  -d '{"text": "abra o navegador e pesquise sobre carros eletricos", "session": "meu-app"}'
```

### 2) Sexta-Feira → seu programa (webhook)

Configure `SEXTA_WEBHOOK_URL=https://seu-app.vercel.app/api/sexta-webhook`. Quando a Sexta precisar avisar/ordenar algo (lembrete, `notify`, pedido do agente), ela faz:

```http
POST <SEXTA_WEBHOOK_URL>
X-Sexta-Event: notify        # notify | reminder | external | ping
Content-Type: application/json

{
  "source": "sexta-feira",
  "event": "notify",
  "ts": 1766450000.0,
  "title": "Sexta-Feira",
  "message": "O build terminou, senhor."
}
```

No seu app (ex.: rota de API no Vercel) basta receber esse POST, validar um segredo combinado (ex.: um campo no payload ou header) e agir: mostrar notificação, disparar automação, atualizar dashboard etc.

### O que vou precisar quando o seu outro programa estiver no ar

1. **URL pública** dele (Vercel) e **URL/endereço público** da Sexta-Feira (túnel ou servidor) para os dois se falarem.
2. **Contrato do webhook**: qual rota do seu app recebe o POST e qual formato de JSON você quer.
3. **Formato das ordens**: quais ações seu app aceita (ex.: `{"action": "abrir_tarefa", "id": 123}`) — a Sexta usa `notify`/webhook ou uma ferramenta dedicada que eu adiciono.
4. **Autenticação**: um segredo compartilhado (header ou campo) para validar as chamadas dos dois lados.
5. **Quem inicia**: se quem manda é você pelo app (app → `/api/v1/command`) ou se a Sexta precisa iniciar (webhook), ou os dois.

---

## Nuvem / acesso remoto

O projeto já nasce pronto para deploy: tudo vem de `.env`, os dados ficam em `SEXTA_HOME` e há `Dockerfile` + `docker-compose.yml`.

```bash
docker compose up -d --build
# painel em http://localhost:8100  (defina SEXTA_API_TOKEN e use HTTPS atrás de um proxy/túnel)
```

Para acessar de fora com segurança (celular, outro PC, Vercel): exponha a porta 8100 por um túnel HTTPS (ex.: Cloudflare Tunnel ou Tailscale Funnel) ou faça deploy do container num VPS. Sempre defina `SEXTA_API_TOKEN` antes de expor.

---

## Segurança

- Nunca commite `.env` nem `data/` — o `.gitignore` já bloqueia.
- `run_shell` recusa padrões destrutivos; `delete_path` exige `SEXTA_ALLOW_DANGEROUS=1`.
- Ao expor o painel/API fora do `localhost`, defina `SEXTA_API_TOKEN` (e prefira HTTPS). As rotas `/api/v1/settings` exigem esse token e nunca devolvem chaves ou tokens em texto puro.
- O bot do Telegram só atende chats em `SEXTA_TELEGRAM_ALLOWED_IDS`.
- Ferramentas que controlam mouse/teclado e navegador rodam no seu PC com os seus privilégios — use com consciência.

---

## Estrutura

```
sexta-feira/
├─ sexta/
│  ├─ brain.py         roteador de provedores (NVIDIA → OpenRouter → Gemini → Ollama)
│  ├─ agents.py        orquestrador + especialistas + delegação
│  ├─ tools.py         ferramentas reais (terminal, arquivos, web, docs, tela, etc.)
│  ├─ memory.py        memória em camadas em SQLite
│  ├─ notify.py        toast do Windows + webhook de saída + ntfy/Discord
│  ├─ integrations.py  ntfy, Discord, clima Open-Meteo, agenda .ics, Home Assistant, notas
│  ├─ autostart.py     início automático com o Windows/sessão
│  ├─ scheduler.py     lembretes em segundo plano
│  ├─ voice.py         STT local (faster-whisper) + TTS local (Piper), saída e microfone
│  ├─ desktop.py       orbe flutuante PyQt6 + bandeja + wake word "Sexta"
│  ├─ settings.py      schema/leitura/gravação segura do .env (desktop + web)
│  ├─ settings_ui.py   janela de configurações do desktop (PyQt6)
│  ├─ server.py        FastAPI: painel/PWA, /chat, /tts, /settings, /api/v1/*
│  ├─ telegram_bot.py  bot do Telegram
│  ├─ cli.py           comando `sexta`
│  └─ web/             interface web (PWA)
├─ scripts/            install.ps1 / install.sh
├─ tests/              testes (pytest)
├─ Dockerfile / docker-compose.yml
├─ .env.example
└─ pyproject.toml
```

## Desenvolvimento

```bash
git clone https://github.com/kokimotoghot/sexta-feira.git
cd sexta-feira
cp .env.example .env            # coloque NVIDIA_API_KEY
uv sync --extra full --extra dev
uv run sexta doctor
uv run pytest -q
uv run sexta serve
```

## Roadmap

- [ ] MCP (cliente e servidor) para plugar skills prontas e outros agentes
- [ ] Playwright com sessão persistente (clicar, preencher formulários)
- [ ] Visão de tela com modelos multimodais
- [ ] Integrações Google (Gmail/Agenda) e WhatsApp
- [ ] Tarefas longas em background que sobrevivem a reinício
- [ ] Deploy gerenciado em nuvem + app no celular
- [ ] Voz mais natural / clonagem de voz autorizada
- [ ] Dashboard de auditoria das ações do agente

## Licença

MIT — veja [LICENSE](LICENSE).
