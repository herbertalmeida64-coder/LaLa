[English](#english) | [Português](#português)

# English

## LaLa: a 100% local personal assistant

LaLa runs entirely on your PC: the models live in Ollama, your conversations and memory stay in
`C:\Users\<you>\.openjarvis`, and nothing is sent to the cloud in normal use. It is OpenJarvis v1.0.4 (original
code, unmodified) with a chat window and several modules built on top of it. The whole app works in English and
Brazilian Portuguese.

### What you need

- Windows 10 or 11.
- Python 3.12 (or 3.13; other versions are not used), with the `py` launcher: https://www.python.org/downloads/windows/
- uv, the package installer: `winget install --id astral-sh.uv -e`
- Ollama: https://ollama.com/download
- Recommended: an NVIDIA graphics card with 8 GB of video memory. It works without one, but slowly.
- Disk space: about 15 GB with the four models and the voice (64 MB more for the optional English voice).

### How to install

1. Extract the zip into a folder with a short path, for example `C:\LaLa`.
2. Double-click `Instalar.cmd`.
3. The installer checks the requirements and, at each step that downloads something, shows the command and asks
   first: Python environment (250 MB), configuration, Ollama models (13 GB), voice and transcription (800 MB,
   optional), English voice (64 MB, optional) and shortcut.
4. Open LaLa from the "LaLa" shortcut on the desktop or with `Abrir LaLa.cmd`.

The first time you open it, LaLa asks which language to use: English or Português (Brasil). You can change it
later in Settings, or with `/language en` and `/language pt`.

To only check the requirements, without installing anything: `Instalar.cmd -SoVerificar`.

The installer shows its messages in English or Portuguese, following the Windows display language. To choose:
`Instalar.cmd -Idioma en` or `Instalar.cmd -Idioma pt`.

The installer does not ask for administrator rights and does not create a service, scheduled task, or autostart
entry. Running it again is safe: it skips whatever is already done.

### What the window does

- Chat in three modes: Quick, Auto (a light model picks the path), and Deep (plan, draft, and review).
- Conversation history with search and categories (History button or Ctrl+H).
- Profile and memory: who you are, how you want your answers, facts to remember (`/remember`).
- Import memory from another AI (`/import-memory`).
- Skills: text instructions that teach a type of task (`/skills`, `/skill <name>`). Five come ready to use, in
  English and Portuguese (creating files and installers, photovoltaic sizing, Delphi review, professional email,
  technical summary), and you create your own with `/skill new <name>`. No skill runs anything.
- Tool library (Tools button or Ctrl+T): exact calculations done by the system, without the model.
  Calculator, unit converter, dates, photovoltaic pre-sizing, modules per string, voltage drop, Ohm's law,
  JSON, Base64, UUID, file hash, and folder summary.
- Create files: `/save` writes the code blocks from the last answer (Dart, scripts, configuration) and `/zip`
  compresses a folder. LaLa writes and compresses; it does not compile or run anything.
- Voice: hear the answers (Listen), speak through the microphone (F2), and continuous conversation (F3).
  Reading aloud in English needs the optional English voice.
- Search your documents and code (RAG): register a folder with `/project`, index it with `/index`, and ask
  with `/ask`. Reads PDF, Word, Excel, Markdown, and code.
- Reminders and tasks, email reading, spreadsheets, web search (off when the app opens), PC control
  (off by default), and a code workshop (`/code`).
- Full settings with Ctrl + comma. The command list is in `/help`. Portuguese command names work too.

### What is and is not in this package

Included: the OpenJarvis v1.0.4 code, the `gui` folder (the window, the modules and the English translations),
the `ponte` folder (phone access), and the launch scripts.

Not included: personal data, memory, conversations, indexed documents, keys, or tokens of whoever built the
package; the models and voices (the installer downloads them from Ollama and Hugging Face); the Android app.

Optional features you set up yourself, if you want: web search (needs your own Brave Search key, in
`.openjarvis\brave_chave.txt`), email reading, and phone access. None of them is needed to chat.

### Privacy

- OpenJarvis telemetry is turned off in the `config.toml` created by the installer (`[analytics] enabled = false`),
  which is the only setting OpenJarvis v1.0.4 reads. The window also sets `DO_NOT_TRACK=1` and
  `OPENJARVIS_NO_ANALYTICS=1`, but OpenJarvis does not read those variables.
- The server, when used, listens only on `127.0.0.1`.
- During installation the installer accesses pypi.org (libraries), ollama.com (models), and huggingface.co
  (voices and transcription). In normal use, the network is used only when web search is turned on.

### Changing models

If your PC is less powerful, open Settings, Models tab, and choose a smaller model for each role
(for example `qwen3.5:2b-q4_K_M` for all of them). Any model installed in Ollama shows up in the list.

### Uninstall

1. Delete this folder.
2. Delete `C:\Users\<you>\.openjarvis` (conversations, memory, voices, and indexes).
3. Delete the "LaLa" shortcut from the desktop.
4. If you want, remove the models with `ollama rm <name>`.

### Licenses and credits

- OpenJarvis: https://github.com/open-jarvis/OpenJarvis, Apache 2.0 license (file `OpenJarvis\LICENSE`).
  The original code is unmodified; everything that was added is in the `gui` and `ponte` folders.
- Voices (rhasspy/piper-voices, MIT repository): "Faber" (Brazilian Portuguese), trained on a CC0 dataset and
  fine-tuned from a base model trained on Hi-Fi TTS, whose license was not checked; "LJ Speech" (English),
  trained from scratch on the public-domain LJ Speech dataset. Transcription: faster-whisper small (Systran).
- The window uses two internal OpenJarvis members (`Jarvis._ensure_engine` and `Jarvis._engine.stream`); that
  is why this package targets v1.0.4 and may need adjustments in future versions.

---

# Português

## LaLa: assistente pessoal 100% local

Um assistente que roda inteiro no seu PC: os modelos ficam no Ollama, as conversas e a memória ficam em
`C:\Users\<você>\.openjarvis`, e nada é enviado para a nuvem no uso normal. É o OpenJarvis v1.0.4 (código
original, sem alterações) com uma janela de conversa e vários módulos feitos por cima dele. O app inteiro
funciona em inglês e em português do Brasil.

### O que você precisa

- Windows 10 ou 11.
- Python 3.12 (ou 3.13; outras versões não são usadas), com o lançador `py`: https://www.python.org/downloads/windows/
- uv, o instalador de pacotes: `winget install --id astral-sh.uv -e`
- Ollama: https://ollama.com/download
- Recomendado: placa NVIDIA com 8 GB de memória de vídeo. Sem ela funciona, mas devagar.
- Espaço em disco: cerca de 15 GB com os quatro modelos e a voz (mais 64 MB da voz em inglês, opcional).

### Como instalar

1. Extraia o zip numa pasta de caminho curto, por exemplo `C:\LaLa`.
2. Clique duas vezes em `Instalar.cmd`.
3. O instalador confere os requisitos e, a cada passo que baixa algo, mostra o comando e pergunta antes:
   ambiente Python (250 MB), configuração, modelos do Ollama (13 GB), voz e transcrição (800 MB, opcional),
   voz em inglês (64 MB, opcional) e atalho.
4. Abra pelo atalho "LaLa" na área de trabalho ou por `Abrir LaLa.cmd`.

Na primeira vez que abrir, o LaLa pergunta o idioma: English ou Português (Brasil). Dá para trocar depois nas
Configurações, ou com `/idioma pt` e `/idioma en`.

Para só conferir os requisitos, sem instalar nada: `Instalar.cmd -SoVerificar`.

As mensagens do instalador saem em inglês ou em português, conforme o idioma do Windows. Para escolher:
`Instalar.cmd -Idioma pt` ou `Instalar.cmd -Idioma en`.

O instalador não pede administrador e não cria serviço, tarefa agendada nem arranque automático. Rodar de novo
é seguro: ele pula o que já está pronto.

### O que a janela faz

- Conversa em três modos: Rápido, Auto (um modelo leve escolhe o caminho) e Profundo (plano, rascunho e revisão).
- Histórico de conversas com busca e categorias (botão Histórico ou Ctrl+H).
- Perfil e memória: quem você é, como quer as respostas, fatos para lembrar (`/lembra`).
- Importar memória de outra IA (`/importar-memoria`).
- Skills: instruções de texto que ensinam um tipo de tarefa (`/skills`, `/skill <nome>`). Vêm cinco prontas, em
  português e em inglês (criar arquivos e instaladores, dimensionamento fotovoltaico, revisão de Delphi, e-mail
  profissional, resumo técnico), e você cria as suas com `/skill nova <nome>`. Nenhuma skill executa nada.
- Biblioteca de ferramentas (botão Ferramentas ou Ctrl+T): contas exatas feitas pelo sistema, sem o modelo.
  Calculadora, conversor de unidades, datas, pré-dimensionamento fotovoltaico, módulos por string, queda de
  tensão, lei de Ohm, JSON, Base64, UUID, hash de arquivo e resumo de pasta.
- Criar arquivos: `/salvar` grava os blocos de código da última resposta (Dart, scripts, configuração) e `/zip`
  compacta uma pasta. O LaLa escreve e compacta; não compila nem executa.
- Voz: ouvir as respostas (Ouvir), falar pelo microfone (F2) e conversa contínua (F3). Ler em voz alta em inglês
  precisa da voz em inglês, opcional.
- Busca nos seus documentos e código (RAG): cadastre uma pasta com `/projeto`, indexe com `/indexar` e pergunte
  com `/consultar`. Lê PDF, Word, Excel, Markdown e código.
- Lembretes e tarefas, leitura de e-mail, planilhas, pesquisa na web (desligada ao abrir), controle do PC
  (desligado por padrão) e oficina de código (`/codar`).
- Configurações completas em Ctrl + vírgula. A lista de comandos está em `/ajuda`. Os nomes em inglês também
  funcionam.

### O que vem e o que não vem neste pacote

Vem: o código do OpenJarvis v1.0.4, a pasta `gui` (a janela, os módulos e as traduções para o inglês), a pasta
`ponte` (acesso pelo celular) e os scripts de abertura.

Não vem: dados pessoais, memória, conversas, documentos indexados, chaves ou tokens de quem montou o pacote; os
modelos e as vozes (o instalador baixa do Ollama e do Hugging Face); o aplicativo Android.

Opcionais que você mesmo configura, se quiser: pesquisa na web (precisa de uma chave própria do Brave Search, em
`.openjarvis\brave_chave.txt`), leitura de e-mail e acesso pelo celular. Nenhum é necessário para conversar.

### Privacidade

- A telemetria do OpenJarvis fica desligada no `config.toml` criado pelo instalador (`[analytics] enabled = false`),
  que é o único ajuste que o OpenJarvis v1.0.4 lê. A janela também define `DO_NOT_TRACK=1` e
  `OPENJARVIS_NO_ANALYTICS=1`, mas o OpenJarvis não lê essas variáveis.
- O servidor, quando usado, escuta só em `127.0.0.1`.
- Durante a instalação há acesso a pypi.org (bibliotecas), ollama.com (modelos) e huggingface.co (vozes e
  transcrição). No uso normal, só com a pesquisa na web ligada.

### Trocar de modelo

Se o seu PC for mais fraco, abra as Configurações, aba Modelos, e escolha um modelo menor para cada papel
(por exemplo `qwen3.5:2b-q4_K_M` em todos). Qualquer modelo instalado no Ollama aparece na lista.

### Desinstalar

1. Apague esta pasta.
2. Apague `C:\Users\<você>\.openjarvis` (conversas, memória, vozes e índices).
3. Apague o atalho "LaLa" da área de trabalho.
4. Se quiser, remova os modelos com `ollama rm <nome>`.

### Licenças e créditos

- OpenJarvis: https://github.com/open-jarvis/OpenJarvis, licença Apache 2.0 (arquivo `OpenJarvis\LICENSE`).
  O código original está sem alterações; tudo o que foi acrescentado está nas pastas `gui` e `ponte`.
- Vozes (rhasspy/piper-voices, repositório MIT): "Faber" (português do Brasil), treinada com um conjunto de dados
  CC0 e ajustada a partir de um modelo-base treinado com o Hi-Fi TTS, cuja licença não foi conferida; "LJ Speech"
  (inglês), treinada do zero com o conjunto LJ Speech, de domínio público. Transcrição: faster-whisper small
  (Systran).
- A janela usa dois membros internos do OpenJarvis (`Jarvis._ensure_engine` e `Jarvis._engine.stream`); por
  isso este pacote vale para a v1.0.4 e pode precisar de ajuste em versões futuras.
