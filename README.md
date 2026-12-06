<p align="center">
  <img src="gui/icone_128.png" width="96" alt="Ícone do LaLa">
</p>

<h1 align="center">LaLa</h1>

<p align="center">
  Assistente pessoal que roda no seu computador, em português do Brasil.<br>
  Construído sobre o <a href="https://github.com/open-jarvis/OpenJarvis">OpenJarvis v1.0.4</a>, com modelos locais no <a href="https://ollama.com">Ollama</a>.
</p>

<p align="center">
  <img src="docs/imagens/principal_escuro.png" width="860" alt="Tela principal do LaLa no tema escuro">
</p>

O LaLa é uma janela de conversa para Windows com memória, histórico, busca nos seus documentos, voz,
ferramentas de cálculo e uma oficina de código. Os modelos de linguagem rodam no Ollama, na sua máquina.
As conversas, a memória e os índices ficam numa pasta do seu usuário. No uso normal nada sai do PC; a pesquisa
na web existe, mas começa desligada e só funciona quando você liga.

Por baixo está o OpenJarvis v1.0.4, sem nenhuma alteração no código dele. Tudo o que o LaLa acrescenta fica nas
pastas `gui`, `ponte`, `empacotar` e `testes`. A seção [O que mudou em relação ao OpenJarvis](#o-que-mudou-em-relação-ao-openjarvis)
explica a diferença em detalhe.

> LaLa usa o OpenJarvis v1.0.4 (github.com/open-jarvis/OpenJarvis), distribuído sob a licença Apache 2.0.
> LaLa não é afiliado ao projeto OpenJarvis nem endossado por ele.

---

## Sumário

- [O que ele faz](#o-que-ele-faz)
- [Capturas de tela](#capturas-de-tela)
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

---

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
  e só grava depois de você confirmar.

**Seus documentos e o seu código (RAG)**
- Cadastre uma pasta de projeto, indexe e pergunte. A resposta cita de onde veio cada trecho.
- Lê PDF, Word, Excel, Markdown e código.
- Busca híbrida: BM25 mais vetores do modelo `qwen3-embedding:0.6b`, num banco SQLite local.
- Ignora pastas de build (`build`, `dist`, `bin`, `obj`, `target`…), arquivos acima de 400 KB e arquivos com
  "token", "secret" ou "credential" no nome.
- O índice pode ir para outro PC, desde que o nome do projeto, os arquivos e o modelo de embeddings sejam os mesmos.

**Oficina de código**
- `/codar <o que mudar>` prepara a alteração numa cópia do projeto e mostra a diferença.
- `/aplicar` grava com backup, `/descartar` joga fora e `/desfazer` restaura o backup.

**Skills**
- Instruções em texto que ensinam um tipo de tarefa. Uma skill é uma pasta com um `SKILL.md`; nenhuma executa nada.
- Vêm cinco prontas: criar arquivos e instaladores, dimensionamento fotovoltaico, revisão de Delphi, e-mail
  profissional e resumo técnico. `/skill nova <nome>` cria uma sua.

**Criar arquivos**
- `/salvar` grava os blocos de código da última resposta (Dart, scripts, configuração); `/salvar zip` já compacta.
- Peça uma tabela e ela sai também em `.xlsx`.
- O LaLa escreve e compacta arquivos. Ele não compila nem instala o que escreveu.

**Ferramentas de resultado exato** (calculadas pelo programa, sem o modelo)
- Calculadora, conversor de unidades e contas com datas.
- Pré-dimensionamento fotovoltaico, módulos por string, queda de tensão e lei de Ohm.
- JSON, Base64, UUID, hash de arquivo e resumo de pasta.

**Voz**
- Lê as respostas em voz alta com o Piper (voz brasileira "Faber").
- Entende a fala pelo microfone com o faster-whisper (modelo small, no processador).
- F2 fala uma vez; F3 abre a conversa contínua por voz.

**Outros**
- Lembretes e tarefas num arquivo local, sem serviço do Windows.
- Leitura de e-mail por IMAP, **só leitura**, com senha de app.
- Pesquisa na web: desligada ao abrir. Usa a API do Brave Search se você puser a sua chave; sem chave, o DuckDuckGo.
- Controle do PC: desligado por padrão. Uma lista fechada de ações (abrir programas e pastas, volume…).
- Experimental: **navegador do LaLa**, uma janela do Edge com perfil próprio, sem os seus logins, comandada
  pelo protocolo de depuração em `127.0.0.1`.
- Experimental: **modo assistido**, que aperta botões de uma janela pelo nome depois do seu "sim". Testado só
  na Calculadora do Windows.

---

## Capturas de tela

As conversas nas imagens são texto de demonstração, gravado por um script de captura com um perfil temporário.

| Conversa | Histórico, tema claro |
|---|---|
| <img src="docs/imagens/conversa_escuro.png" alt="Conversa no tema escuro"> | <img src="docs/imagens/historico_claro.png" alt="Painel de histórico no tema claro"> |

| Ferramentas de elétrica e solar | Modelos por papel |
|---|---|
| <img src="docs/imagens/ferramentas.png" alt="Biblioteca de ferramentas, aba Elétrica e solar"> | <img src="docs/imagens/configuracoes_modelos.png" alt="Configurações, aba Modelos"> |

| Pesquisa na web e raciocínio ligados | Configurações gerais |
|---|---|
| <img src="docs/imagens/opcoes_web_raciocinio.png" alt="Caixa de mensagem com pesquisa na web e raciocínio ligados"> | <img src="docs/imagens/configuracoes_geral.png" alt="Configurações, aba Geral"> |

<p align="center">
  <img src="docs/imagens/perfil.png" width="520" alt="Janela de perfil e memória">
</p>

---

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
| Interface | Linha de comando, servidor de API e app de desktop | Janela própria em tkinter, em português, com tema claro e escuro e zoom de 90% a 130% |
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
o LaLa está preso à v1.0.4: uma versão nova do OpenJarvis pode mudar esses membros e exigir ajuste na janela.

### O que o LaLa bloqueia

O `jarvis-local.ps1` roda a linha de comando do OpenJarvis com estas travas:

- Recusa os subcomandos `mine`, `pearl`, `connect`, `serve`, `start`, `restart`, `gateway`, `host`, `tunnel`,
  `self-update`, `scheduler`, `quickstart` e `_bootstrap`.
- Recusa `skill sync`, `skill install` e `skill update`.
- Aponta o motor NIM para uma porta local morta, porque na v1.0.4 ele consulta um endereço externo a cada pergunta.
- Desliga a consulta de atualização no PyPI e o acesso das bibliotecas da Hugging Face à rede.

O LaLa não cria serviço do Windows, tarefa agendada nem arranque automático.

---

## Requisitos

- Windows 10 ou 11.
- Python 3.12 (serve de 3.10 a 3.13).
- [uv](https://github.com/astral-sh/uv), para montar o ambiente Python.
- [Ollama](https://ollama.com).
- Recomendado: placa NVIDIA com 8 GB de memória de vídeo. Sem placa de vídeo funciona, mas devagar; não há
  medição feita em processador.
- Cerca de 15 GB em disco: 13 GB dos quatro modelos e 800 MB da voz.

Testado numa única máquina: Windows 11, i7-14650HX, 32 GB de RAM e RTX 5060 de notebook.

---

## Instalação

### A partir deste repositório

```powershell
git clone https://github.com/herbertalmeida64-coder/LaLa.git
cd LaLa
powershell -NoProfile -ExecutionPolicy Bypass -File empacotar\montar.ps1
```

O `montar.ps1` gera a pasta `dist\LaLa-Setup` (e um `.zip` dela) só com o necessário para instalar. Antes de
compactar ele procura nome de usuário, caminhos pessoais, bancos de dados e arquivos de chave, e para se achar
algum. Depois:

```powershell
dist\LaLa-Setup\Instalar.cmd
```

### O que o instalador faz

1. Confere Python, uv e Ollama. Para só conferir, sem instalar nada: `Instalar.cmd -SoVerificar`.
2. A cada passo que baixa algo, mostra o comando e pergunta antes:
   - ambiente Python (cerca de 250 MB, do pypi.org);
   - `config.toml` com a telemetria desligada;
   - modelos do Ollama (cerca de 13 GB, do ollama.com);
   - voz, opcional (cerca de 800 MB, do huggingface.co);
   - atalho "LaLa" na área de trabalho.
3. Não pede administrador. Rodar de novo é seguro: ele pula o que já está pronto.

Depois abra pelo atalho ou por `Abrir LaLa.cmd`.

---

## Primeiros passos

1. Abra o LaLa e escreva na caixa de mensagem. Enter envia; Shift+Enter quebra a linha.
2. Clique no ícone de pessoa, na lateral, e preencha **Sobre mim** e **Como responder**.
3. Para perguntar sobre os seus arquivos: `/projeto adicionar Meu Site = C:\Projetos\MeuSite`, depois
   `/projeto meu site`, `/indexar` e `/consultar <pergunta>`.
4. Abra as Ferramentas (Ctrl+T) e clique em **Usar** num comando para ver o formato.
5. `/ajuda` mostra a lista completa de comandos.

| Atalho | Ação |
|---|---|
| F2 | Falar uma vez |
| F3 | Conversa contínua por voz |
| Ctrl+H | Histórico |
| Ctrl+T | Ferramentas |
| Ctrl + vírgula | Configurações |

---

## Comandos

| Grupo | Comandos |
|---|---|
| Conversa | `/compactar`, `/refazer`, `/exportar`, `/historico`, `/renomear`, `/categoria`, `/config`, `/ajuda` |
| Memória | `/lembra`, `/importar-memoria` |
| Voz | `/voz ligar`, `/voz desligar`, `/voz parar` |
| Skills | `/skills`, `/skill <nome>`, `/skill desligar`, `/skill ver <nome>`, `/skill nova <nome>` |
| Arquivos | `/salvar`, `/salvar zip`, `/zip <pasta>`, `/saida`, `/arquivos` |
| Ferramentas | `/ferramentas`, `/calc`, `/converter`, `/dias`, `/fv`, `/strings`, `/queda`, `/ohm`, `/hash`, `/pasta`, `/json` |
| Lembretes | `/lembrete`, `/tarefa`, `/lembretes`, `/feito`, `/apagar` |
| Projetos e código | `/projetos`, `/projeto`, `/codar`, `/aplicar`, `/descartar`, `/desfazer`, `/indexar`, `/buscar`, `/explicar`, `/consultar`, `/indice` |
| E-mail | `/emails`, `/email <n>`, `/emails resumo` |
| PC e navegador | `/pc`, `/fazer`, `/liberar`, `/liberados`, `/bloquear`, `/nav …` (só com "Controlar o PC" ligado) |

Exemplos: `/calc 15% de 380`, `/converter 12 kWh em MJ`, `/dias hoje + 45`,
`/fv consumo=650 hsp=5,2 modulo=550`, `/lembrete amanhã às 9h ligar para o cliente`.

---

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

Num PC sem placa de vídeo, use `qwen3.5:2b-q4_K_M` em todos os papéis. Qualquer modelo instalado no Ollama
aparece na lista.

---

## Privacidade

- **Telemetria:** desligada no `config.toml` (`[analytics] enabled = false`), que é o único ajuste que o
  OpenJarvis v1.0.4 lê. A janela avisa se encontrar a telemetria ligada. Ela também define `DO_NOT_TRACK=1` e
  `OPENJARVIS_NO_ANALYTICS=1`, mas o OpenJarvis não lê essas variáveis.
- **Rede no uso normal:** só o Ollama em `127.0.0.1`. A pesquisa na web, a leitura de e-mail e a ponte para o
  celular só funcionam se você configurar e ligar.
- **Rede na instalação:** pypi.org (bibliotecas), ollama.com (modelos) e huggingface.co (voz).
- **Chaves:** a chave do Brave e o token da ponte ficam em arquivos no seu perfil e nunca aparecem na janela.
- **Controle do PC e modo assistido:** desligados por padrão, com lista fechada de ações, recusa de janelas
  sensíveis (navegadores, terminais, gerenciadores de senha, e-mail) e registro em `acoes.log`.

---

## Onde ficam os seus dados

Tudo em `C:\Users\<você>\.openjarvis`:

| Caminho | Conteúdo |
|---|---|
| `config.toml` | Configuração do OpenJarvis (com a telemetria desligada) |
| `SOUL.md`, `USER.md`, `MEMORY.md` | Como responder, quem você é, fatos para lembrar |
| `gui.json`, `build.json` | Preferências da janela e configuração dos papéis |
| `historico\` | Conversas |
| `projetos.json`, `rag\` | Projetos cadastrados e índices de busca |
| `skills\` | Suas skills |
| `voz\` | Voz Piper e modelo Whisper |
| `saida\` | Arquivos criados com `/salvar` e `/zip` |

Para testar sem tocar no seu perfil, defina `OPENJARVIS_HOME` com outra pasta antes de abrir. Os testes fazem isso.

---

## Estrutura do repositório

```
LaLa/
├── README.md
├── LICENSE                 Licença do código do LaLa
├── NOTICE                  Atribuição ao OpenJarvis
├── Abrir LaLa.cmd          Abre a janela
├── LaLa remoto.cmd         Abre a ponte para o celular (experimental)
├── jarvis-local.ps1        Linha de comando do OpenJarvis com bloqueios
├── gui/                    A janela e os módulos
│   ├── jarvis_gui.pyw      Janela principal
│   ├── rag.py              Índice e busca nos documentos
│   ├── oficina.py          Oficina de código
│   ├── skills.py           Skills
│   ├── skills_padrao/      As cinco skills prontas
│   ├── ferramentas.py      Ferramentas de resultado exato
│   ├── historico.py        Histórico e categorias
│   ├── importar_memoria.py Importar memória de outra IA
│   ├── voz.py, ouvir.py    Falar e ouvir
│   ├── lembretes.py        Lembretes e tarefas
│   ├── email_leitura.py    E-mail só leitura
│   ├── planilhas.py        Tabelas em .xlsx
│   ├── arquivos.py         /salvar e /zip
│   ├── pesquisa_web.py     Pesquisa na web (opcional)
│   ├── controle_pc.py      Controle do PC (opcional)
│   ├── navegador.py        Navegador do LaLa (experimental)
│   ├── modo_assistido.py   Modo assistido (experimental)
│   ├── icones.py, gerar_icone.py
│   └── icone_*.png, jarvis.ico
├── ponte/
│   └── jarvis_ponte.py     Ponte HTTP local (127.0.0.1:8765) para um app Android em teste
├── empacotar/              montar.ps1, Instalar.ps1, Instalar.cmd, LEIA-ME.md
├── testes/                 Testes da janela, do RAG e script de capturas
├── docs/imagens/           Capturas usadas neste README
└── OpenJarvis/             OpenJarvis v1.0.4, sem alterações (com o LICENSE e o README originais)
```

Alguns arquivos ainda têm "jarvis" no nome (`jarvis_gui.pyw`, `jarvis_ponte.py`, `jarvis-local.ps1`,
`jarvis.ico`). Ficaram assim de propósito quando o projeto passou a se chamar LaLa, para não quebrar atalhos.

A janela usa só a biblioteca padrão do Python e o que já vem com o OpenJarvis. Voz e transcrição usam bibliotecas
que o instalador põe numa pasta separada do perfil.

---

## Testes

Os testes abrem a janela real com um perfil temporário (`OPENJARVIS_HOME`) e não tocam no seu perfil.

```powershell
$py = "OpenJarvis\.venv\Scripts\python.exe"
& $py testes\t_ferr.py   gui <pasta para capturas>   # ferramentas: 51 verificações
& $py testes\t_hist.py   gui <pasta para capturas>   # histórico: 27
& $py testes\t_config.py gui <pasta para capturas>   # configurações: 17
& $py testes\t_mem.py    gui                         # memória e importação: 18
& $py testes\t_skills.py gui [modelo]                # skills: 55 sem modelo, 61 com modelo
& $py testes\t_portavel.py gui                       # índice portátil: 9 (precisa do Ollama com o modelo de embeddings)
```

Na última rodada (06/12/2026), os cinco primeiros passaram por inteiro: 51, 27, 17, 18 e 55.
O `t_portavel` e o `t_skills` com modelo não entraram nessa rodada.

---

## Limitações conhecidas

- Testado num único computador. Não há medição de velocidade nem de qualidade das respostas.
- Preso ao OpenJarvis v1.0.4, porque a janela usa dois membros internos dele.
- A janela não desenha tabelas Markdown; elas aparecem com as barras.
- Nunca testados: cliques reais do mouse e menus de botão direito, zoom de 115%, reconhecimento da voz de outras
  pessoas, o instalador que o modelo escreve e o script do Inno Setup.
- O navegador do LaLa errou o plano em parte dos testes; o modo assistido só foi testado na Calculadora.
- As ferramentas de energia solar fazem pré-dimensionamento. Não substituem o projeto elétrico nem o responsável técnico.
- A ponte para o celular existe, mas o app Android não está publicado.

---

## Desinstalar

1. Apague a pasta do LaLa.
2. Apague `C:\Users\<você>\.openjarvis` (conversas, memória, voz e índices).
3. Apague o atalho "LaLa" da área de trabalho.
4. Se quiser, remova os modelos com `ollama rm <nome>`.

---

## Licença e créditos

- **OpenJarvis** v1.0.4: https://github.com/open-jarvis/OpenJarvis, licença Apache 2.0
  (`OpenJarvis/LICENSE`). O código original está sem alterações.
- **Código do LaLa** (`gui`, `ponte`, `empacotar`, `testes` e scripts da raiz): licença Apache 2.0 (`LICENSE`).
- **Baixados pelo instalador, fora deste repositório:** modelos Qwen pelo Ollama, voz Piper "Faber"
  (rhasspy/piper-voices) e faster-whisper small (Systran). Cada um tem a sua licença; confira na fonte antes de
  redistribuir ou de usar comercialmente.

O nome OpenJarvis pertence aos seus autores. Este projeto é "baseado no OpenJarvis" e não usa o nome ou a marca
dele para se promover.
