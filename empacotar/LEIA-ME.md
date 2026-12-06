# LaLa: assistente pessoal 100% local

Um assistente que roda inteiro no seu PC: os modelos ficam no Ollama, as conversas e a memória ficam em
`C:\Users\<você>\.openjarvis`, e nada é enviado para a nuvem. É o OpenJarvis v1.0.4 (código original, sem
alterações) com uma janela de conversa e vários módulos feitos por cima dele.

## O que você precisa

- Windows 10 ou 11.
- Python 3.12 (serve de 3.10 a 3.13): https://www.python.org/downloads/windows/
- uv, o instalador de pacotes: `winget install --id astral-sh.uv -e`
- Ollama: https://ollama.com/download
- Recomendado: placa NVIDIA com 8 GB de memória de vídeo. Sem ela funciona, mas devagar.
- Espaço em disco: cerca de 15 GB com os quatro modelos e a voz.

## Como instalar

1. Extraia o zip numa pasta de caminho curto, por exemplo `C:\LaLa`.
2. Clique duas vezes em `Instalar.cmd`.
3. O instalador confere os requisitos e, a cada passo que baixa algo, mostra o comando e pergunta antes:
   ambiente Python (250 MB), configuração, modelos do Ollama (13 GB), voz (800 MB, opcional) e atalho.
4. Abra pelo atalho "LaLa" na área de trabalho ou por `Abrir LaLa.cmd`.

Para só conferir os requisitos, sem instalar nada: `Instalar.cmd -SoVerificar`.

O instalador não pede administrador e não cria serviço, tarefa agendada nem arranque automático. Rodar de novo
é seguro: ele pula o que já está pronto.

## O que a janela faz

- Conversa em três modos: Rápido, Auto (um modelo leve escolhe o caminho) e Profundo (plano, rascunho e revisão).
- Histórico de conversas com busca e categorias (botão Histórico ou Ctrl+H).
- Perfil e memória: quem você é, como quer as respostas, fatos para lembrar (`/lembra`).
- Importar memória de outra IA (`/importar-memoria`).
- Skills: instruções de texto que ensinam um tipo de tarefa (`/skills`, `/skill <nome>`). Vêm cinco prontas
  (criar arquivos e instaladores, dimensionamento fotovoltaico, revisão de Delphi, e-mail profissional, resumo
  técnico) e você cria as suas com `/skill nova <nome>`. Nenhuma skill executa nada.
- Biblioteca de ferramentas (botão Ferramentas ou Ctrl+T): contas exatas feitas pelo sistema, sem o modelo.
  Calculadora, conversor de unidades, datas, pré-dimensionamento fotovoltaico, módulos por string, queda de
  tensão, lei de Ohm, JSON, Base64, UUID, hash de arquivo e resumo de pasta.
- Criar arquivos: `/salvar` grava os blocos de código da última resposta (Dart, scripts, configuração) e `/zip`
  compacta uma pasta. O LaLa escreve e compacta; não compila nem executa.
- Voz: ouvir as respostas, falar pelo microfone (F2) e conversa contínua (F3).
- Busca nos seus documentos e código (RAG): cadastre uma pasta com `/projeto`, indexe com `/indexar` e pergunte
  com `/consultar`. Lê PDF, Word, Excel, Markdown e código.
- Lembretes e tarefas, leitura de e-mail, planilhas, pesquisa na web (desligada ao abrir), controle do PC
  (desligado por padrão) e oficina de código (`/codar`).
- Configurações completas em Ctrl + vírgula. A lista de comandos está em `/ajuda`.

## O que vem e o que não vem neste pacote

Vem: o código do OpenJarvis v1.0.4, a pasta `gui` (a janela e os módulos), a pasta `ponte` (acesso pelo celular)
e os scripts de abertura.

Não vem: dados pessoais, memória, conversas, documentos indexados, chaves ou tokens de quem montou o pacote; os
modelos (o instalador baixa do Ollama e do Hugging Face); o aplicativo Android.

Opcionais que você mesmo configura, se quiser: pesquisa na web (precisa de uma chave própria do Brave Search, em
`.openjarvis\brave_chave.txt`), leitura de e-mail e acesso pelo celular. Nenhum é necessário para conversar.

## Privacidade

- A telemetria do OpenJarvis fica desligada no `config.toml` criado pelo instalador (`[analytics] enabled = false`),
  e a janela define `DO_NOT_TRACK=1` e `OPENJARVIS_NO_ANALYTICS=1`.
- O servidor, quando usado, escuta só em `127.0.0.1`.
- Durante a instalação há acesso a pypi.org (bibliotecas), ollama.com (modelos) e huggingface.co (voz).
  No uso normal, só com a pesquisa na web ligada.

## Trocar de modelo

Se o seu PC for mais fraco, abra as Configurações, aba Modelos, e escolha um modelo menor para cada papel
(por exemplo `qwen3.5:2b-q4_K_M` em todos). Qualquer modelo instalado no Ollama aparece na lista.

## Desinstalar

1. Apague esta pasta.
2. Apague `C:\Users\<você>\.openjarvis` (conversas, memória, voz e índices).
3. Apague o atalho "LaLa" da área de trabalho.
4. Se quiser, remova os modelos com `ollama rm <nome>`.

## Licenças e créditos

- OpenJarvis: https://github.com/open-jarvis/OpenJarvis, licença Apache 2.0 (arquivo `OpenJarvis\LICENSE`).
  O código original está sem alterações; tudo o que foi acrescentado está nas pastas `gui` e `ponte`.
- Voz: Piper (voz Faber) e faster-whisper, baixados dos projetos originais.
- A janela usa dois membros internos do OpenJarvis (`LaLa._ensure_engine` e `LaLa._engine.stream`); por
  isso este pacote vale para a v1.0.4 e pode precisar de ajuste em versões futuras.
