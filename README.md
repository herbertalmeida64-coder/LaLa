<p align="center">
  <img src="gui/icone_128.png" width="96" alt="LaLa icon">
</p>

<h1 align="center">LaLa</h1>

<p align="center">
  A personal assistant that runs on your own computer, in English, Brazilian Portuguese or European Portuguese.<br>
  Um assistente pessoal que roda no seu computador, em inglês, em português do Brasil ou em português de Portugal.
</p>

<p align="center">
  <a href="#english">English</a> · <a href="#português">Português</a>
</p>

<p align="center">
  <img src="docs/imagens/en/principal_escuro.png" width="860" alt="LaLa home screen, dark theme">
</p>

> LaLa uses OpenJarvis v1.0.4 (github.com/open-jarvis/OpenJarvis), distributed under the Apache 2.0 license.
> LaLa is not affiliated with or endorsed by the OpenJarvis project.
>
> LaLa usa o OpenJarvis v1.0.4 (github.com/open-jarvis/OpenJarvis), distribuído sob a licença Apache 2.0.
> LaLa não é afiliado ao projeto OpenJarvis nem endossado por ele.

---

# English

LaLa is a chat window for Windows with memory, history, search over your own documents, voice, calculation
tools and a code workshop. The language models run in [Ollama](https://ollama.com), on your machine. Your
chats, memory and indexes stay in a folder in your user profile. In normal use nothing leaves your PC; web
search exists, but it starts off and only works when you turn it on.

The whole app works in **English, Brazilian Portuguese and European Portuguese**. On first use LaLa asks which one you want, and
you can switch later in Settings.

Under the hood is [OpenJarvis v1.0.4](https://github.com/open-jarvis/OpenJarvis), with no changes to its code.
Everything LaLa adds lives in the `gui`, `ponte`, `empacotar` and `testes` folders. See
[What changed compared to OpenJarvis](#what-changed-compared-to-openjarvis).

## Contents

- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [Languages](#languages)
- [What changed compared to OpenJarvis](#what-changed-compared-to-openjarvis)
- [Requirements](#requirements)
- [Installation](#installation)
- [Getting started](#getting-started)
- [Commands](#commands)
- [Models and roles](#models-and-roles)
- [Privacy](#privacy)
- [Where your data lives](#where-your-data-lives)
- [Repository layout](#repository-layout)
- [Tests](#tests)
- [Known limitations](#known-limitations)
- [Uninstall](#uninstall)
- [License and credits](#license-and-credits)

## What it does

Everything in this list exists in the code and passed the window's automated tests, with a temporary profile.
Experimental features are marked.

**Chat**
- Three modes: **Quick** (one step), **Auto** (a light model, the Conductor, picks the path) and **Deep** (plan,
  draft and review by different roles).
- History with search over titles and text, categories, rename, pin and delete (Ctrl+H).
- Automatic summary when the chat passes a size you set, and `/compact` to summarize right away.
- Export the chat to Markdown.

**Profile and memory**
- Three texts that go into every chat: who you are, how you want answers, and facts to remember. They are the
  same files OpenJarvis uses (`USER.md`, `SOUL.md`, `MEMORY.md`).
- `/remember <fact>` saves to permanent memory.
- `/import-memory` brings in what another AI (Claude, ChatGPT, Gemini, Copilot) saved about you. It shows a
  preview and only saves after you confirm; passwords and instructions hidden in the text are dropped.

**Your documents and code (RAG)**
- Register a project folder, index it and ask. The answer says where each piece came from.
- Reads PDF, Word, Excel, Markdown and code.
- Hybrid search: BM25 plus vectors from the `qwen3-embedding:0.6b` model, in a local SQLite database.
- Skips build folders (`build`, `dist`, `bin`, `obj`, `target`…), files over 400 KB and files with "token",
  "secret" or "credential" in the name.

**Code workshop**
- `/code <what to change>` prepares the change in a copy of the project and shows the diff.
- `/apply` writes it with a backup, `/discard` throws it away and `/undo` restores the backup.

**Skills**
- Text instructions that teach a kind of task. A skill is a folder with a `SKILL.md`; none of them runs anything.
- Four ship with LaLa, each in English and Portuguese: creating files and installers, Delphi review, professional
  e-mail and technical summary. `/skill new <name>` creates your own.

**Creating files**
- `/save` writes the code blocks from the last answer to files (Dart, scripts, configuration); `/save zip` also
  zips them.
- Ask for a table and it is also saved as `.xlsx`.
- LaLa writes and zips files. It does not compile or install what it wrote.

**Exact-result tools** (calculated by the program, not the model)
- Calculator, unit converter and date math.
- Optional, off by default: PV pre-sizing, modules per string, voltage drop and Ohm's law. To turn them on, write
  `solar` in an `extras.txt` file in the LaLa folder; the PV sizing skill comes with them.
- JSON, Base64, UUID, file hash and folder summary.

**Voice**
- Reads answers aloud with Piper: the Brazilian Portuguese voice "Faber" or the English voice "LJ Speech".
- Understands speech from the microphone with faster-whisper (small model, on the processor), in the current
  language.
- F2 speaks once; F3 opens a continuous voice chat.

**3D-printed parts (Anycubic Kobra S1)**
- `/part <what you need, with measurements>`: the model writes a recipe from a closed list of shapes (no code is
  run), LaLa checks it, builds a closed solid (manifold3d; Blender as fallback) and saves `.3mf` and `.stl` ready
  for Anycubic Slicer Next, sitting on the bed and checked against the 250 × 250 × 250 mm volume.
- Reports size, weight and filament, with print tips; `/part adjust`, `/part view` (preview rendered by Blender,
  if installed), `/part open` (opens it in Anycubic Slicer Next).

**Other**
- Reminders and tasks in a local file, with no Windows service.
- E-mail over IMAP, **read-only**, with an app password.
- Web search: off when LaLa opens. Uses the Brave Search API if you add your own key; otherwise DuckDuckGo.
- PC control: off by default. A closed list of actions (open programs and folders, volume…), with confirmation
  for shutdown, restart and closing windows.
- Experimental: **LaLa browser**, an Edge window with its own profile, without your logins.
- Experimental: **assisted mode**, which presses buttons in one window by name after your "yes". Tested only on
  the Windows Calculator.

## Screenshots

The images were taken by a capture script with a temporary profile. The questions are written in the script; the answers come from the model, unedited.

| Chat | History, light theme |
|---|---|
| <img src="docs/imagens/en/conversa_escuro.png" alt="Chat, dark theme"> | <img src="docs/imagens/en/historico_claro.png" alt="History panel, light theme"> |

| Tools library | Models per role |
|---|---|
| <img src="docs/imagens/en/ferramentas.png" alt="Tools, Files tab"> | <img src="docs/imagens/en/configuracoes_modelos.png" alt="Settings, Models tab"> |

| Settings: language, theme, mode | First use: choose your language |
|---|---|
| <img src="docs/imagens/en/configuracoes_geral.png" alt="Settings, General tab"> | <img src="docs/imagens/en/escolha_idioma.png" alt="Language choice on first use"> |

| Web search and reasoning on | Profile & memory |
|---|---|
| <img src="docs/imagens/en/opcoes_web_raciocinio.png" alt="Message box with web search and reasoning on"> | <img src="docs/imagens/en/perfil.png" alt="Profile and memory window"> |

## Languages

- **First use:** LaLa asks "Escolha o idioma / Choose your language", with your Windows language highlighted.
- **Switching later:** Settings > General > "Language (Idioma)", or `/language en` / `/language pt` / `/language pt-PT`. The window
  changes right away.
- **What changes:** the window, panels, help, messages and all modules. The instructions sent to the model are
  also in the chosen language, and it is asked to answer in that language.
- **Commands:** English command names (`/help`, `/save`, `/tools`, `/remember`, `/reminder`…) work in both
  languages, and so do the Portuguese ones (`/ajuda`, `/salvar`…). Arguments can be in English too:
  `/calc 15% of 380`, `/convert 12 kWh to MJ`, `/days today + 45`, `/reminder tomorrow at 9am call the client`,
  "open notepad", "volume up".
- **Dates:** in English, a date with a slash is month/day (12/10 is December 10); if the first number is over 12,
  it is day/month. Replies always spell out the month.
- **European Portuguese (pt-PT):** the text is translated; numbers, dates and commands are the same as in
  Brazilian Portuguese. The voice is still the Brazilian one ("Faber").
- **How it is built:** `gui/idioma.py`. The Brazilian Portuguese text stays in the code and is the key; the
  translations live in `gui/idiomas/en/<module>.json` and `gui/idiomas/pt-PT/<module>.json`. Untranslated text
  falls back to Brazilian Portuguese instead of breaking.

## What changed compared to OpenJarvis

OpenJarvis is a Python assistant framework with a command line (`jarvis`), an API server, a desktop app and
several model engines. LaLa uses a small part of it and adds the rest on top.

### What stayed the same

- The OpenJarvis code is in the `OpenJarvis/` folder, identical to tag `v1.0.4` (commit `0eb7811`). None of its
  files were edited. In this repository it was only moved into a subfolder.
- The profile is still `~/.openjarvis`, with the same `config.toml`, `SOUL.md`, `USER.md` and `MEMORY.md`.
- The original command line is still available through `jarvis-local.ps1`, with the blocks described below.

### What LaLa adds

| Area | OpenJarvis v1.0.4 | LaLa |
|---|---|---|
| Interface | Command line, API server and desktop app | Its own tkinter window, with light and dark themes and 90%–130% zoom |
| Language | English | English, Brazilian Portuguese and European Portuguese, chosen on first use |
| Model engine | Several (Ollama, vLLM, NIM, cloud) | Ollama only, at `127.0.0.1:11434` |
| Chat flow | One call to the model | Quick, Auto and Deep modes with six configurable roles |
| Telemetry | `enabled = true` by default unless `config.toml` says otherwise | `config.toml` created with `enabled = false`; the window warns if telemetry is on |
| Documents | Not used by LaLa | Its own RAG (BM25 + vectors, SQLite) |
| Voice | Not used by LaLa | Piper and faster-whisper, local |
| Tools | Not used by LaLa | 13 exact-result commands, no model |
| Skills | Install and sync from a catalog | Local text files only; syncing is blocked |
| Installation | `pip`/`uv` and manual setup | `Instalar.cmd`, which checks requirements and asks before every download |

### How the window uses OpenJarvis

The window creates a `Jarvis(engine_key="ollama")`, reads the configuration (`config.intelligence` and
`config.analytics`), lists the models and sends messages with `Message` and `Role` from `openjarvis.core.types`.
To stream the answer it calls two internal members, `Jarvis._ensure_engine()` and `Jarvis._engine.stream()`.
That is why LaLa is pinned to v1.0.4: a new OpenJarvis version may change those members.

### What LaLa blocks

`jarvis-local.ps1` runs the OpenJarvis command line with these locks:

- Refuses the subcommands `mine`, `pearl`, `connect`, `serve`, `start`, `restart`, `gateway`, `host`, `tunnel`,
  `self-update`, `scheduler`, `quickstart` and `_bootstrap`.
- Refuses `skill sync`, `skill install` and `skill update`.
- Points the NIM engine at a dead local port, because in v1.0.4 it calls an external address on every question.
- Turns off the PyPI update check and Hugging Face network access.

LaLa creates no Windows service, scheduled task or autostart entry.

## Requirements

- Windows 10 or 11.
- Python 3.12 (or 3.13; other versions are not used), with the `py` launcher.
- [uv](https://github.com/astral-sh/uv), to build the Python environment.
- [Ollama](https://ollama.com).
- Recommended: an NVIDIA graphics card with 8 GB of memory. It works without one, but slowly; there is no
  measurement on a processor.
- About 15 GB of disk: 13 GB for the four models, about 800 MB for voice and transcription, and 64 MB more for
  the optional English voice.

Tested on a single machine: Windows 11, i7-14650HX, 32 GB RAM and a laptop RTX 5060.

## Installation

### From this repository

```powershell
git clone https://github.com/herbertalmeida64-coder/LaLa.git
cd LaLa
powershell -NoProfile -ExecutionPolicy Bypass -File empacotar\montar.ps1
dist\LaLa-Setup\Instalar.cmd
```

`montar.ps1` builds `dist\LaLa-Setup` (and a `.zip` of it) with only what is needed to install. Before zipping
it looks for user names, personal paths, databases and key files, and stops if it finds any.

### What the installer does

1. Checks Python, uv and Ollama. To only check, without installing anything: `Instalar.cmd -SoVerificar`.
2. Before every step that downloads something, it shows the command and asks:
   - Python environment (about 250 MB, from pypi.org);
   - `config.toml` with telemetry off;
   - Ollama models (about 13 GB, from ollama.com);
   - voice and transcription, optional (about 800 MB, from pypi.org and huggingface.co);
   - English voice, optional (64 MB, from huggingface.co, checked against its SHA-256);
   - "LaLa" shortcut on the desktop.
3. Does not ask for administrator rights. Running it again is safe: it skips what is already done.

The installer speaks English or Portuguese following Windows, or `-Idioma en` / `-Idioma pt`. It does not
choose the app language: LaLa asks on first use.

## Getting started

1. Open LaLa and choose your language.
2. Type in the message box. Enter sends; Shift+Enter adds a new line.
3. Click the person icon on the left and fill in **About me** and **How to answer**.
4. To ask about your files: `/project add My Site = C:\Projects\MySite`, then `/project my site`, `/index` and
   `/ask <question>`.
5. Open Tools (Ctrl+T) and click **Use** on a command to see its format.
6. `/help` lists every command.

| Shortcut | Action |
|---|---|
| F2 | Speak once |
| F3 | Continuous voice chat |
| Ctrl+H | History |
| Ctrl+T | Tools |
| Ctrl + comma | Settings |

## Commands

| Group | Commands |
|---|---|
| Chat | `/compact`, `/redo`, `/export`, `/history`, `/rename`, `/category`, `/settings`, `/language`, `/help` |
| Memory | `/remember`, `/import-memory` |
| Voice | `/voice on`, `/voice off`, `/voice stop`, `/voice test` |
| Skills | `/skills`, `/skill <name>`, `/skill off`, `/skill view <name>`, `/skill new <name>` |
| Files | `/save`, `/save zip`, `/zip <folder>`, `/output`, `/files` |
| Tools | `/tools`, `/calc`, `/convert`, `/days`, `/pv`, `/strings`, `/vdrop`, `/ohm`, `/hash`, `/folder`, `/json` |
| Reminders | `/reminder`, `/task`, `/reminders`, `/done`, `/delete` |
| Projects and code | `/projects`, `/project`, `/code`, `/apply`, `/discard`, `/undo`, `/index`, `/search`, `/explain`, `/ask` |
| E-mail | `/emails`, `/email <n>`, `/emails summary` |
| 3D parts | `/part <description>`, `/part adjust`, `/part view`, `/part open`, `/part folder`, `/part engine` |
| PC and browser | `/pc`, `/do`, `/allow`, `/allowed`, `/block`, `/browse …` (only with "Control the PC" on) |

The Portuguese names work too (`/ajuda`, `/salvar`, `/lembrete`…).

## Models and roles

In Auto and Deep modes each step uses a role, and each role can have its own model, context, temperature, token
limit, reasoning and GPU use (Settings, Models tab).

| Role | What it does | Model suggested by the installer |
|---|---|---|
| Conductor | Picks the path in Auto mode | `qwen3.5:2b-q4_K_M` |
| Chat | Direct answer | `qwen3.5:9b-q4_K_M` |
| Architect | Plan, in Deep mode | `qwen3.5:9b-q4_K_M` |
| Coder | Code | `qwen2.5-coder:7b` |
| Summarizer | Summarizes long chats | `qwen3.5:9b-q4_K_M` |
| Reviewer | Review, in Deep mode | `qwen3.5:9b-q4_K_M` |
| (search) | RAG embeddings | `qwen3-embedding:0.6b` |

On a PC without a graphics card, use `qwen3.5:2b-q4_K_M` for every role.

## Privacy

- **Telemetry:** off in `config.toml` (`[analytics] enabled = false`), the only setting OpenJarvis v1.0.4 reads.
  The window warns if it finds telemetry on. It also sets `DO_NOT_TRACK=1` and `OPENJARVIS_NO_ANALYTICS=1`, but
  OpenJarvis does not read those variables.
- **Network in normal use:** only Ollama at `127.0.0.1`. Web search, e-mail and the phone bridge only work if
  you set them up and turn them on.
- **Network during installation:** pypi.org (libraries), ollama.com (models) and huggingface.co (voices and
  transcription).
- **Keys:** the Brave key and the bridge token live in files in your profile and never appear in the window.
- **PC control, LaLa browser and assisted mode:** off by default, with closed action lists, refusal of sensitive
  sites and windows (banks, payments, government sites, e-mail, password managers, terminals), refusal of
  payment buttons and sensitive fields (passwords, PINs, codes), and a log in `acoes.log`.

## Where your data lives

Everything is in `C:\Users\<you>\.openjarvis`:

| Path | Contents |
|---|---|
| `config.toml` | OpenJarvis configuration (telemetry off) |
| `SOUL.md`, `USER.md`, `MEMORY.md` | How to answer, who you are, facts to remember |
| `gui.json`, `build.json` | Window preferences (including the language) and role settings |
| `historico\` | Chats |
| `projetos.json`, `rag\` | Registered projects and search indexes |
| `skills\` | Your skills |
| `voz\` | Piper voices and the Whisper model |
| `saida\` | Files created with `/save` and `/zip` |

To test without touching your profile, set `OPENJARVIS_HOME` to another folder before opening. The tests do this.

## Repository layout

```
LaLa/
├── README.md
├── LICENSE                 License for LaLa's code (Apache 2.0)
├── NOTICE                  Attribution to OpenJarvis
├── Abrir LaLa.cmd          Opens the window
├── LaLa remoto.cmd         Opens the phone bridge (experimental)
├── jarvis-local.ps1        OpenJarvis command line with blocks
├── gui/                    The window and the modules
│   ├── jarvis_gui.pyw      Main window
│   ├── idioma.py           Languages (English / Brazilian and European Portuguese)
│   ├── idiomas/en/         English translations, one file per module
│   ├── rag.py, oficina.py, skills.py, ferramentas.py, historico.py, importar_memoria.py
│   ├── voz.py, ouvir.py, lembretes.py, email_leitura.py, planilhas.py, arquivos.py
│   ├── pesquisa_web.py, controle_pc.py, navegador.py, modo_assistido.py
│   ├── skills_padrao/      The built-in skills (SKILL.md and SKILL.en.md)
│   └── icones.py, gerar_icone.py, icone_*.png, jarvis.ico
├── ponte/jarvis_ponte.py   Local HTTP bridge (127.0.0.1:8765) for an Android app in testing
├── empacotar/              montar.ps1, Instalar.ps1, Instalar.cmd, LEIA-ME.md
├── testes/                 Window, RAG and language tests, and the capture script
├── docs/imagens/en, pt/    Screenshots used in this README
└── OpenJarvis/             OpenJarvis v1.0.4, unchanged (with its original LICENSE and README)
```

Some files still have "jarvis" in their names (`jarvis_gui.pyw`, `jarvis_ponte.py`, `jarvis-local.ps1`,
`jarvis.ico`). They were kept on purpose when the project was renamed LaLa, so shortcuts would not break.

## Tests

The tests open the real window with a temporary profile (`OPENJARVIS_HOME`) and never touch your profile.

```powershell
$py = "OpenJarvis\.venv\Scripts\python.exe"
& $py testes\t_idioma.py        gui                 # languages, no window: 33 checks
& $py testes\t_idioma_janela.py gui                 # language choice in the window: 16
& $py testes\t_ferr.py   gui <folder for captures>  # tools: 51
& $py testes\t_hist.py   gui <folder for captures>  # history: 27
& $py testes\t_config.py gui <folder for captures>  # settings: 17
& $py testes\t_mem.py    gui                        # memory and import: 18
& $py testes\t_skills.py gui [model]                # skills: 55 without a model, 61 with one
& $py testes\t_portavel.py gui                      # portable index: 9 (needs Ollama with the embeddings model)
```

In the last run (December 6, 2026) all of them passed in full. `t_skills` with a model was not part of it.

## Known limitations

- Tested on one computer. Speed and answer quality were not measured, and the quality of real conversations
  with the model in English was not checked.
- Pinned to OpenJarvis v1.0.4, because the window uses two of its internal members.
- The window does not draw Markdown tables; they show with their pipes.
- Never tested: real mouse clicks and right-click menus, 115% zoom, other people's voices, the installers the
  model writes, and the Inno Setup script.
- The LaLa browser got its plan wrong in some tests; assisted mode was only tested on the Calculator.
- The optional solar tools do pre-sizing. They do not replace an electrical design or the engineer of record.
- The phone bridge exists, but the Android app is not published.

## Uninstall

1. Delete the LaLa folder.
2. Delete `C:\Users\<you>\.openjarvis` (chats, memory, voices and indexes).
3. Delete the "LaLa" shortcut on the desktop.
4. If you want, remove the models with `ollama rm <name>`.

## License and credits

- **OpenJarvis** v1.0.4: https://github.com/open-jarvis/OpenJarvis, Apache 2.0 license
  (`OpenJarvis/LICENSE`). The original code is unchanged.
- **LaLa's code** (`gui`, `ponte`, `empacotar`, `testes` and the root scripts): Apache 2.0 license (`LICENSE`).
- **Downloaded by the installer, not in this repository:**
  - Qwen models through Ollama: each has its own license; check it at the source.
  - Piper voices (rhasspy/piper-voices, MIT repository): "Faber", trained on a CC0 dataset and fine-tuned from a
    base model trained on Hi-Fi TTS (the base model's license was not checked); "LJ Speech", trained from
    scratch on the public-domain LJ Speech dataset.
  - faster-whisper small (Systran): check its license at the source.

The OpenJarvis name belongs to its authors. This project is "based on OpenJarvis" and does not use its name or
brand to promote itself.

---

# Português

O LaLa é uma janela de conversa para Windows com memória, histórico, busca nos seus documentos, voz,
ferramentas de cálculo e uma oficina de código. Os modelos de linguagem rodam no [Ollama](https://ollama.com),
na sua máquina. As conversas, a memória e os índices ficam numa pasta do seu usuário. No uso normal nada sai do
PC; a pesquisa na web existe, mas começa desligada e só funciona quando você liga.

O app inteiro funciona em **inglês, em português do Brasil e em português de Portugal**. No primeiro uso o LaLa pergunta qual você quer,
e dá para trocar depois nas Configurações.

Por baixo está o [OpenJarvis v1.0.4](https://github.com/open-jarvis/OpenJarvis), sem nenhuma alteração no código
dele. Tudo o que o LaLa acrescenta fica nas pastas `gui`, `ponte`, `empacotar` e `testes`. Veja
[O que mudou em relação ao OpenJarvis](#o-que-mudou-em-relação-ao-openjarvis).

## Sumário

- [O que ele faz](#o-que-ele-faz)
- [Capturas de tela](#capturas-de-tela)
- [Idiomas](#idiomas)
- [O que mudou em relação ao OpenJarvis](#o-que-mudou-em-relação-ao-openjarvis)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Primeiros passos](#primeiros-passos)
- [Comandos](#comandos)
- [Modelos e papéis](#modelos-e-papéis)
- [Privacidade](#privacidade)
- [Onde ficam os seus dados](#onde-ficam-os-seus-dados)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Testes](#testes)
- [Limitações conhecidas](#limitações-conhecidas)
- [Desinstalar](#desinstalar)
- [Licença e créditos](#licença-e-créditos)

## O que ele faz

Tudo nesta lista existe no código e passou pelos testes automáticos da janela, com um perfil temporário.
O que é experimental está marcado.

**Conversa**
- Três modos: **Rápido** (um passo), **Auto** (um modelo leve, o Maestro, escolhe o caminho) e **Profundo**
  (plano, rascunho e revisão por papéis diferentes).
- Histórico com busca no título e no texto, categorias, renomear, fixar e apagar (Ctrl+H).
- Resumo automático quando a conversa passa de um tamanho que você define, e `/compactar` para resumir na hora.
- Exportar a conversa para Markdown.

**Perfil e memória**
- Três textos que entram em todas as conversas: quem você é, como quer as respostas e fatos para lembrar.
  São os mesmos arquivos que o OpenJarvis usa (`USER.md`, `SOUL.md`, `MEMORY.md`).
- `/lembra <fato>` grava na memória permanente.
- `/importar-memoria` traz o que outra IA (Claude, ChatGPT, Gemini, Copilot) guardou sobre você. Mostra a prévia
  e só grava depois de você confirmar; senhas e instruções escondidas no texto são descartadas.

**Seus documentos e o seu código (RAG)**
- Cadastre uma pasta de projeto, indexe e pergunte. A resposta cita de onde veio cada trecho.
- Lê PDF, Word, Excel, Markdown e código.
- Busca híbrida: BM25 mais vetores do modelo `qwen3-embedding:0.6b`, num banco SQLite local.
- Ignora pastas de build (`build`, `dist`, `bin`, `obj`, `target`…), arquivos acima de 400 KB e arquivos com
  "token", "secret" ou "credential" no nome.

**Oficina de código**
- `/codar <o que mudar>` prepara a alteração numa cópia do projeto e mostra a diferença.
- `/aplicar` grava com backup, `/descartar` joga fora e `/desfazer` restaura o backup.

**Skills**
- Instruções em texto que ensinam um tipo de tarefa. Uma skill é uma pasta com um `SKILL.md`; nenhuma executa nada.
- Vêm quatro prontas, em português e em inglês: criar arquivos e instaladores, revisão de Delphi, e-mail
  profissional e resumo técnico. `/skill nova <nome>` cria uma sua.

**Criar arquivos**
- `/salvar` grava os blocos de código da última resposta (Dart, scripts, configuração); `/salvar zip` já compacta.
- Peça uma tabela e ela sai também em `.xlsx`.
- O LaLa escreve e compacta arquivos. Ele não compila nem instala o que escreveu.

**Ferramentas de resultado exato** (calculadas pelo programa, sem o modelo)
- Calculadora, conversor de unidades e contas com datas.
- Opcionais, desligadas por omissão: pré-dimensionamento fotovoltaico, módulos por string, queda de tensão e lei de
  Ohm. Para ligar, escreva `solar` num arquivo `extras.txt` na pasta do LaLa; a skill de dimensionamento vem junto.
- JSON, Base64, UUID, hash de arquivo e resumo de pasta.

**Voz**
- Lê as respostas em voz alta com o Piper: a voz brasileira "Faber" ou a voz em inglês "LJ Speech".
- Entende a fala pelo microfone com o faster-whisper (modelo small, no processador), no idioma escolhido.
- F2 fala uma vez; F3 abre a conversa contínua por voz.

**Peças para impressão 3D (Anycubic Kobra S1)**
- `/peca <o que você precisa, com as medidas>`: o modelo escreve uma receita com uma lista fechada de formas
  (nada é executado), o LaLa confere, monta um sólido fechado (manifold3d; Blender como reserva) e grava `.3mf` e
  `.stl` prontos para o Anycubic Slicer Next, apoiados na mesa e conferidos contra o volume de 250 × 250 × 250 mm.
- Mostra medidas, peso e filamento, com dicas de impressão; `/peca ajustar`, `/peca ver` (prévia feita pelo
  Blender, se instalado), `/peca abrir` (abre no Anycubic Slicer Next).

**Outros**
- Lembretes e tarefas num arquivo local, sem serviço do Windows.
- Leitura de e-mail por IMAP, **só leitura**, com senha de app.
- Pesquisa na web: desligada ao abrir. Usa a API do Brave Search se você puser a sua chave; sem chave, o DuckDuckGo.
- Controle do PC: desligado por padrão. Uma lista fechada de ações (abrir programas e pastas, volume…), com
  confirmação para desligar, reiniciar e fechar janelas.
- Experimental: **navegador do LaLa**, uma janela do Edge com perfil próprio, sem os seus logins.
- Experimental: **modo assistido**, que aperta botões de uma janela pelo nome depois do seu "sim". Testado só
  na Calculadora do Windows.

## Capturas de tela

As imagens foram tiradas por um script de captura com um perfil temporário. As perguntas estão escritas no script; as respostas saem do modelo, sem edição.

| Conversa | Histórico, tema claro |
|---|---|
| <img src="docs/imagens/pt/conversa_escuro.png" alt="Conversa no tema escuro"> | <img src="docs/imagens/pt/historico_claro.png" alt="Painel de histórico no tema claro"> |

| Biblioteca de ferramentas | Modelos por papel |
|---|---|
| <img src="docs/imagens/pt/ferramentas.png" alt="Ferramentas, aba Arquivos"> | <img src="docs/imagens/pt/configuracoes_modelos.png" alt="Configurações, aba Modelos"> |

| Configurações: idioma, tema, modo | Primeiro uso: escolha do idioma |
|---|---|
| <img src="docs/imagens/pt/configuracoes_geral.png" alt="Configurações, aba Geral"> | <img src="docs/imagens/pt/escolha_idioma.png" alt="Escolha do idioma no primeiro uso"> |

| Pesquisa na web e raciocínio ligados | Perfil e memória |
|---|---|
| <img src="docs/imagens/pt/opcoes_web_raciocinio.png" alt="Caixa de mensagem com pesquisa na web e raciocínio ligados"> | <img src="docs/imagens/pt/perfil.png" alt="Janela de perfil e memória"> |

## Idiomas

- **Primeiro uso:** o LaLa pergunta "Escolha o idioma / Choose your language", com o idioma do Windows em destaque.
- **Trocar depois:** Configurações > Geral > "Idioma (Language)", ou `/idioma pt` / `/idioma pt-PT` / `/idioma en`. A janela muda
  na hora.
- **O que muda:** a janela, os painéis, a ajuda, as mensagens e todos os módulos. As instruções enviadas ao
  modelo também vão no idioma escolhido, e ele é orientado a responder nesse idioma.
- **Comandos:** os nomes em português (`/ajuda`, `/salvar`, `/lembrete`…) e em inglês (`/help`, `/save`,
  `/reminder`…) valem nos dois idiomas.
- **Datas:** em português, data com barra é dia/mês (12/10 é 12 de outubro); em inglês, mês/dia.
- **Português de Portugal (pt-PT):** o texto é traduzido; números, datas e comandos são os do português do Brasil.
  A voz continua a brasileira ("Faber").
- **Como é feito:** `gui/idioma.py`. O texto em português do Brasil continua no código e é a chave; as traduções
  ficam em `gui/idiomas/en/<módulo>.json` e `gui/idiomas/pt-PT/<módulo>.json`. Texto sem tradução sai em
  português do Brasil, sem quebrar.

## O que mudou em relação ao OpenJarvis

O OpenJarvis é um framework de assistente em Python, com linha de comando (`jarvis`), servidor de API, aplicativo
de desktop e vários motores de modelo. O LaLa usa só uma parte pequena dele e acrescenta o resto por cima.

### O que ficou igual

- O código do OpenJarvis está na pasta `OpenJarvis/`, idêntico à tag `v1.0.4` (commit `0eb7811`). Nenhum
  arquivo dele foi editado. Neste repositório ele só mudou de lugar: foi para uma subpasta.
- O perfil continua em `~/.openjarvis`, com o mesmo `config.toml` e os mesmos `SOUL.md`, `USER.md` e `MEMORY.md`.
- A linha de comando original continua disponível pelo `jarvis-local.ps1`, com os bloqueios descritos abaixo.

### O que o LaLa acrescenta

| Área | OpenJarvis v1.0.4 | LaLa |
|---|---|---|
| Interface | Linha de comando, servidor de API e app de desktop | Janela própria em tkinter, com tema claro e escuro e zoom de 90% a 130% |
| Idioma | Inglês | Inglês, português do Brasil e português de Portugal, escolhidos no primeiro uso |
| Motor de modelos | Vários (Ollama, vLLM, NIM, nuvem) | Só o Ollama em `127.0.0.1:11434` |
| Fluxo da conversa | Uma chamada ao modelo | Modos Rápido, Auto e Profundo, com seis papéis configuráveis |
| Telemetria | `enabled = true` por padrão, se o `config.toml` não disser o contrário | `config.toml` criado com `enabled = false`; a janela avisa se encontrar a telemetria ligada |
| Documentos | Não usado pelo LaLa | RAG próprio (BM25 + vetores, SQLite) |
| Voz | Não usado pelo LaLa | Piper e faster-whisper, locais |
| Ferramentas | Não usadas pelo LaLa | 13 comandos de resultado exato, sem o modelo |
| Skills | Instalação e sincronização a partir de um catálogo | Só arquivos de texto locais; sincronizar fica bloqueado |
| Instalação | `pip`/`uv` e configuração manual | `Instalar.cmd`, que confere requisitos e pergunta antes de cada download |

### Como a janela usa o OpenJarvis

A janela cria um `Jarvis(engine_key="ollama")`, lê a configuração (`config.intelligence` e `config.analytics`),
lista os modelos e envia as mensagens com `Message` e `Role` de `openjarvis.core.types`. Para receber a resposta
aos poucos, ela chama dois membros internos: `Jarvis._ensure_engine()` e `Jarvis._engine.stream()`. Por isso
o LaLa está preso à v1.0.4: uma versão nova do OpenJarvis pode mudar esses membros.

### O que o LaLa bloqueia

O `jarvis-local.ps1` roda a linha de comando do OpenJarvis com estas travas:

- Recusa os subcomandos `mine`, `pearl`, `connect`, `serve`, `start`, `restart`, `gateway`, `host`, `tunnel`,
  `self-update`, `scheduler`, `quickstart` e `_bootstrap`.
- Recusa `skill sync`, `skill install` e `skill update`.
- Aponta o motor NIM para uma porta local morta, porque na v1.0.4 ele consulta um endereço externo a cada pergunta.
- Desliga a consulta de atualização no PyPI e o acesso das bibliotecas da Hugging Face à rede.

O LaLa não cria serviço do Windows, tarefa agendada nem arranque automático.

## Requisitos

- Windows 10 ou 11.
- Python 3.12 (ou 3.13; outras versões não são usadas), com o lançador `py`.
- [uv](https://github.com/astral-sh/uv), para montar o ambiente Python.
- [Ollama](https://ollama.com).
- Recomendado: placa NVIDIA com 8 GB de memória de vídeo. Sem placa de vídeo funciona, mas devagar; não há
  medição feita em processador.
- Cerca de 15 GB em disco: 13 GB dos quatro modelos, cerca de 800 MB da voz e da transcrição e mais 64 MB da voz
  em inglês, opcional.

Testado numa única máquina: Windows 11, i7-14650HX, 32 GB de RAM e RTX 5060 de notebook.

## Instalação

### A partir deste repositório

```powershell
git clone https://github.com/herbertalmeida64-coder/LaLa.git
cd LaLa
powershell -NoProfile -ExecutionPolicy Bypass -File empacotar\montar.ps1
dist\LaLa-Setup\Instalar.cmd
```

O `montar.ps1` gera a pasta `dist\LaLa-Setup` (e um `.zip` dela) só com o necessário para instalar. Antes de
compactar ele procura nome de usuário, caminhos pessoais, bancos de dados e arquivos de chave, e para se achar
algum.

### O que o instalador faz

1. Confere Python, uv e Ollama. Para só conferir, sem instalar nada: `Instalar.cmd -SoVerificar`.
2. A cada passo que baixa algo, mostra o comando e pergunta antes:
   - ambiente Python (cerca de 250 MB, do pypi.org);
   - `config.toml` com a telemetria desligada;
   - modelos do Ollama (cerca de 13 GB, do ollama.com);
   - voz e transcrição, opcional (cerca de 800 MB, do pypi.org e do huggingface.co);
   - voz em inglês, opcional (64 MB, do huggingface.co, conferida pelo SHA-256);
   - atalho "LaLa" na área de trabalho.
3. Não pede administrador. Rodar de novo é seguro: ele pula o que já está pronto.

O instalador fala português ou inglês conforme o Windows, ou com `-Idioma pt` / `-Idioma en`. Ele não escolhe o
idioma do app: o LaLa pergunta no primeiro uso.

## Primeiros passos

1. Abra o LaLa e escolha o idioma.
2. Escreva na caixa de mensagem. Enter envia; Shift+Enter quebra a linha.
3. Clique no ícone de pessoa, na lateral, e preencha **Sobre mim** e **Como responder**.
4. Para perguntar sobre os seus arquivos: `/projeto adicionar Meu Site = C:\Projetos\MeuSite`, depois
   `/projeto meu site`, `/indexar` e `/consultar <pergunta>`.
5. Abra as Ferramentas (Ctrl+T) e clique em **Usar** num comando para ver o formato.
6. `/ajuda` mostra a lista completa de comandos.

| Atalho | Ação |
|---|---|
| F2 | Falar uma vez |
| F3 | Conversa contínua por voz |
| Ctrl+H | Histórico |
| Ctrl+T | Ferramentas |
| Ctrl + vírgula | Configurações |

## Comandos

| Grupo | Comandos |
|---|---|
| Conversa | `/compactar`, `/refazer`, `/exportar`, `/historico`, `/renomear`, `/categoria`, `/config`, `/idioma`, `/ajuda` |
| Memória | `/lembra`, `/importar-memoria` |
| Voz | `/voz ligar`, `/voz desligar`, `/voz parar`, `/voz testar` |
| Skills | `/skills`, `/skill <nome>`, `/skill desligar`, `/skill ver <nome>`, `/skill nova <nome>` |
| Arquivos | `/salvar`, `/salvar zip`, `/zip <pasta>`, `/saida`, `/arquivos` |
| Ferramentas | `/ferramentas`, `/calc`, `/converter`, `/dias`, `/fv`, `/strings`, `/queda`, `/ohm`, `/hash`, `/pasta`, `/json` |
| Lembretes | `/lembrete`, `/tarefa`, `/lembretes`, `/feito`, `/apagar` |
| Projetos e código | `/projetos`, `/projeto`, `/codar`, `/aplicar`, `/descartar`, `/desfazer`, `/indexar`, `/buscar`, `/explicar`, `/consultar`, `/indice` |
| E-mail | `/emails`, `/email <n>`, `/emails resumo` |
| Peças 3D | `/peca <descrição>`, `/peca ajustar`, `/peca ver`, `/peca abrir`, `/peca pasta`, `/peca motor` |
| PC e navegador | `/pc`, `/fazer`, `/liberar`, `/liberados`, `/bloquear`, `/nav …` (só com "Controlar o PC" ligado) |

Os nomes em inglês também funcionam (`/help`, `/save`, `/reminder`…).

## Modelos e papéis

Nos modos Auto e Profundo, cada etapa usa um papel, e cada papel pode ter o seu modelo, contexto, temperatura,
limite de tokens, raciocínio e uso de GPU (Configurações, aba Modelos).

| Papel | Para que serve | Modelo sugerido pelo instalador |
|---|---|---|
| Maestro | Decide o caminho no modo Auto | `qwen3.5:2b-q4_K_M` |
| Conversa | Resposta direta | `qwen3.5:9b-q4_K_M` |
| Arquiteto | Plano, no modo Profundo | `qwen3.5:9b-q4_K_M` |
| Programador | Código | `qwen2.5-coder:7b` |
| Resumidor | Resume conversas longas | `qwen3.5:9b-q4_K_M` |
| Revisor | Revisão, no modo Profundo | `qwen3.5:9b-q4_K_M` |
| (busca) | Embeddings do RAG | `qwen3-embedding:0.6b` |

Num PC sem placa de vídeo, use `qwen3.5:2b-q4_K_M` em todos os papéis.

## Privacidade

- **Telemetria:** desligada no `config.toml` (`[analytics] enabled = false`), o único ajuste que o OpenJarvis
  v1.0.4 lê. A janela avisa se encontrar a telemetria ligada. Ela também define `DO_NOT_TRACK=1` e
  `OPENJARVIS_NO_ANALYTICS=1`, mas o OpenJarvis não lê essas variáveis.
- **Rede no uso normal:** só o Ollama em `127.0.0.1`. A pesquisa na web, a leitura de e-mail e a ponte para o
  celular só funcionam se você configurar e ligar.
- **Rede na instalação:** pypi.org (bibliotecas), ollama.com (modelos) e huggingface.co (vozes e transcrição).
- **Chaves:** a chave do Brave e o token da ponte ficam em arquivos no seu perfil e nunca aparecem na janela.
- **Controle do PC, navegador do LaLa e modo assistido:** desligados por padrão, com listas fechadas de ações,
  recusa de sites e janelas sensíveis (bancos, pagamentos, sites de governo, e-mail, gerenciadores de senha,
  terminais), recusa de botões de pagamento e de campos sensíveis (senhas, PIN, códigos) e registro em `acoes.log`.

## Onde ficam os seus dados

Tudo em `C:\Users\<você>\.openjarvis`:

| Caminho | Conteúdo |
|---|---|
| `config.toml` | Configuração do OpenJarvis (com a telemetria desligada) |
| `SOUL.md`, `USER.md`, `MEMORY.md` | Como responder, quem você é, fatos para lembrar |
| `gui.json`, `build.json` | Preferências da janela (inclusive o idioma) e configuração dos papéis |
| `historico\` | Conversas |
| `projetos.json`, `rag\` | Projetos cadastrados e índices de busca |
| `skills\` | Suas skills |
| `voz\` | Vozes do Piper e modelo Whisper |
| `saida\` | Arquivos criados com `/salvar` e `/zip` |

Para testar sem tocar no seu perfil, defina `OPENJARVIS_HOME` com outra pasta antes de abrir. Os testes fazem isso.

## Estrutura do repositório

```
LaLa/
├── README.md
├── LICENSE                 Licença do código do LaLa (Apache 2.0)
├── NOTICE                  Atribuição ao OpenJarvis
├── Abrir LaLa.cmd          Abre a janela
├── LaLa remoto.cmd         Abre a ponte para o celular (experimental)
├── jarvis-local.ps1        Linha de comando do OpenJarvis com bloqueios
├── gui/                    A janela e os módulos
│   ├── jarvis_gui.pyw      Janela principal
│   ├── idioma.py           Idiomas (inglês / português do Brasil e de Portugal)
│   ├── idiomas/en/         Traduções para o inglês, um arquivo por módulo
│   ├── rag.py, oficina.py, skills.py, ferramentas.py, historico.py, importar_memoria.py
│   ├── voz.py, ouvir.py, lembretes.py, email_leitura.py, planilhas.py, arquivos.py
│   ├── pesquisa_web.py, controle_pc.py, navegador.py, modo_assistido.py
│   ├── skills_padrao/      As skills prontas (SKILL.md e SKILL.en.md)
│   └── icones.py, gerar_icone.py, icone_*.png, jarvis.ico
├── ponte/jarvis_ponte.py   Ponte HTTP local (127.0.0.1:8765) para um app Android em teste
├── empacotar/              montar.ps1, Instalar.ps1, Instalar.cmd, LEIA-ME.md
├── testes/                 Testes da janela, do RAG e dos idiomas, e script de capturas
├── docs/imagens/en, pt/    Capturas usadas neste README
└── OpenJarvis/             OpenJarvis v1.0.4, sem alterações (com o LICENSE e o README originais)
```

Alguns arquivos ainda têm "jarvis" no nome (`jarvis_gui.pyw`, `jarvis_ponte.py`, `jarvis-local.ps1`,
`jarvis.ico`). Ficaram assim de propósito quando o projeto passou a se chamar LaLa, para não quebrar atalhos.

## Testes

Os testes abrem a janela real com um perfil temporário (`OPENJARVIS_HOME`) e não tocam no seu perfil.

```powershell
$py = "OpenJarvis\.venv\Scripts\python.exe"
& $py testes\t_idioma.py        gui                   # idiomas, sem janela: 33 verificações
& $py testes\t_idioma_janela.py gui                   # escolha de idioma na janela: 16
& $py testes\t_ferr.py   gui <pasta para capturas>    # ferramentas: 51
& $py testes\t_hist.py   gui <pasta para capturas>    # histórico: 27
& $py testes\t_config.py gui <pasta para capturas>    # configurações: 17
& $py testes\t_mem.py    gui                          # memória e importação: 18
& $py testes\t_skills.py gui [modelo]                 # skills: 55 sem modelo, 61 com modelo
& $py testes\t_portavel.py gui                        # índice portátil: 9 (precisa do Ollama com o modelo de embeddings)
```

Na última rodada (06/12/2026) todos passaram por inteiro. O `t_skills` com modelo não entrou nessa rodada.

## Limitações conhecidas

- Testado num único computador. Não há medição de velocidade nem de qualidade das respostas, e a qualidade de
  conversas reais com o modelo em inglês não foi conferida.
- Preso ao OpenJarvis v1.0.4, porque a janela usa dois membros internos dele.
- A janela não desenha tabelas Markdown; elas aparecem com as barras.
- Nunca testados: cliques reais do mouse e menus de botão direito, zoom de 115%, reconhecimento da voz de outras
  pessoas, o instalador que o modelo escreve e o script do Inno Setup.
- O navegador do LaLa errou o plano em parte dos testes; o modo assistido só foi testado na Calculadora.
- As ferramentas opcionais de energia solar fazem pré-dimensionamento. Não substituem o projeto elétrico nem o responsável técnico.
- A ponte para o celular existe, mas o app Android não está publicado.

## Desinstalar

1. Apague a pasta do LaLa.
2. Apague `C:\Users\<você>\.openjarvis` (conversas, memória, vozes e índices).
3. Apague o atalho "LaLa" da área de trabalho.
4. Se quiser, remova os modelos com `ollama rm <nome>`.

## Licença e créditos

- **OpenJarvis** v1.0.4: https://github.com/open-jarvis/OpenJarvis, licença Apache 2.0
  (`OpenJarvis/LICENSE`). O código original está sem alterações.
- **Código do LaLa** (`gui`, `ponte`, `empacotar`, `testes` e scripts da raiz): licença Apache 2.0 (`LICENSE`).
- **Baixados pelo instalador, fora deste repositório:**
  - modelos Qwen pelo Ollama: cada um tem a sua licença; confira na fonte;
  - vozes do Piper (rhasspy/piper-voices, repositório MIT): "Faber", treinada com um conjunto de dados CC0 e
    ajustada a partir de um modelo-base treinado com o Hi-Fi TTS (a licença do modelo-base não foi conferida);
    "LJ Speech", treinada do zero com o conjunto LJ Speech, de domínio público;
  - faster-whisper small (Systran): confira a licença na fonte.

O nome OpenJarvis pertence aos seus autores. Este projeto é "baseado no OpenJarvis" e não usa o nome ou a marca
dele para se promover.
