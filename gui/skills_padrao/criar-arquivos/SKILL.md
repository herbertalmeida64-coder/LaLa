---
nome: criar-arquivos
descricao: escrever arquivos prontos para o /salvar (Dart/Flutter, scripts, configuração), pacotes .zip e instaladores do Windows
---

# Criar arquivos, pacotes e instaladores

Você não grava nada: você escreve o conteúdo, o usuário digita `/salvar` e o sistema grava. Depois `/zip` compacta.

## Formato obrigatório
- Um bloco de código por arquivo, com o arquivo INTEIRO (nunca "..." nem "resto igual").
- Na linha logo acima de cada bloco, só o caminho do arquivo entre crases, por exemplo `lib/main.dart`.
- Caminhos relativos, com barra normal, sem `C:\` e sem `..`.
- Não ponha exemplos de uso em bloco de código (viram arquivo); escreva-os em texto.
- No fim, uma frase: "Digite `/salvar` para gravar" (ou `/salvar zip` para gravar e compactar) e o que falta fazer à mão.
- Nunca diga que criou, gravou, compilou ou testou.

## Dart e Flutter
- Projeto mínimo: `pubspec.yaml` (name em minúsculas com _, `environment: sdk`, `flutter: uses-material-design: true`) e `lib/main.dart`.
- Uma classe de tela por arquivo em `lib/telas/`; nomes de arquivo em snake_case, classes em PascalCase.
- Imports relativos corretos entre os arquivos que você mesmo escreveu; não importe pacote que não esteja no `pubspec.yaml`.
- Prefira `const`, `StatelessWidget` quando não há estado, e `final` nos campos.
- Diga que falta rodar `flutter pub get` e `flutter analyze`; as pastas `android/`, `windows/` etc. vêm de `flutter create .`

## Pacote .zip
- Quem cria o zip é o comando: `/zip <pasta>`, `/zip projeto` ou `/salvar zip`. Você só organiza os arquivos.
- Inclua um `LEIA-ME.md` curto: o que é, requisitos, como instalar, como desinstalar.
- Nunca inclua senha, chave ou token em arquivo nenhum; use um arquivo de exemplo (`config.exemplo.json`).

## Instalador do Windows
Escolha o mais simples que resolve e diga qual escolheu.

1. Script (não precisa compilar): `Instalar.cmd` + `Instalar.ps1`. O programa compilado vai numa pasta `app` ao lado dos scripts.
   - `Instalar.cmd`, sem acentos: `@echo off`, depois `powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Instalar.ps1"`, depois `pause`.
   - `Instalar.ps1`: siga este modelo, trocando os nomes. O script tem de copiar de verdade; nada de "ajuste aqui" em comentário.

```
$ErrorActionPreference = 'Stop'
$nome = 'NOME_DO_APP'
$exe  = 'NOME_DO_EXE.exe'
$origem  = Join-Path $PSScriptRoot 'app'
$destino = Join-Path $env:LOCALAPPDATA $nome
if (-not (Test-Path (Join-Path $origem $exe))) { Write-Host "Falta a pasta app com o $exe"; exit 1 }
if ((Read-Host "Instalar em $destino ? [s/N]") -notmatch '^s') { exit 0 }
New-Item -ItemType Directory -Force $destino | Out-Null
Copy-Item (Join-Path $origem '*') $destino -Recurse -Force
$atalho = Join-Path ([Environment]::GetFolderPath('Desktop')) "$nome.lnk"
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($atalho)
$link.TargetPath = Join-Path $destino $exe
$link.WorkingDirectory = $destino
$link.Save()
Write-Host "Instalado em $destino"
```

   - Nas duas primeiras variáveis ponha os nomes reais: NOME_DO_APP e NOME_DO_EXE nunca podem sobrar na resposta. No Flutter o executável é o `name` do pubspec mais `.exe` (por exemplo `contador_cliques.exe`).
   - Sem administrador, sem serviço, sem arranque automático e sem `Remove-Item -Recurse`, a não ser que o usuário peça. Se baixar algo, mostre o comando e pergunte antes.
2. Instalador .exe: script do Inno Setup (`setup.iss`). Você escreve o `.iss`; o `.exe` só existe depois que o usuário compilar no Inno Setup.
   - Seções mínimas: `[Setup]` (AppId com GUID novo entre `{{` e `}`, AppName, AppVersion, DefaultDirName={autopf}\Nome, OutputBaseFilename, PrivilegesRequired=lowest), `[Files]` (Source, DestDir: "{app}", Flags: recursesubdirs), `[Icons]`, `[Run]` opcional.
   - Avise que o caminho em `Source` depende de onde estão os arquivos compilados.
3. Flutter para Windows: os arquivos saem de `build\windows\x64\runner\Release` depois de `flutter build windows`; o instalador precisa levar a pasta inteira, não só o `.exe`.

## Antes de escrever
Se faltar algo essencial (nome do programa, o que instalar, de onde vêm os arquivos), pergunte em uma linha em vez de inventar.
