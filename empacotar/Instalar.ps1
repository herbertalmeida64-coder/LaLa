# Instalar.ps1 - instala o LaLa (OpenJarvis v1.0.4 + a janela) na pasta onde este arquivo está.
#
# - Não precisa de administrador, não cria serviço, tarefa agendada nem arranque automático.
# - Cada passo que baixa ou instala algo mostra o comando e pergunta antes.
# - Uso:  clique duas vezes em Instalar.cmd      (ou)      .\Instalar.ps1 -SoVerificar
param([switch]$SoVerificar)

$ErrorActionPreference = 'Stop'
$raiz = $PSScriptRoot
$fonte = Join-Path $raiz 'OpenJarvis'
$venvPy = Join-Path $fonte '.venv\Scripts\python.exe'
$dados = Join-Path $env:USERPROFILE '.openjarvis'
$modelos = @(
    @{ nome = 'qwen3.5:9b-q4_K_M';     uso = 'conversa, plano, revisão (principal)' },
    @{ nome = 'qwen3.5:2b-q4_K_M';     uso = 'Maestro (escolhe o caminho; leve)' },
    @{ nome = 'qwen2.5-coder:7b';      uso = 'Programador' },
    @{ nome = 'qwen3-embedding:0.6b';  uso = 'busca por significado nos seus documentos' }
)

function Titulo($texto) { Write-Host ''; Write-Host "== $texto ==" -ForegroundColor Cyan }
function Aviso($texto)  { Write-Host "   $texto" -ForegroundColor Yellow }
function Certo($texto)  { Write-Host "   OK  $texto" -ForegroundColor Green }
function Perguntar($texto) { return ((Read-Host "   $texto [s/N]") -match '^(s|sim|y|yes)$') }
function Mostrar($comando) { Write-Host "   > $comando" -ForegroundColor DarkGray }

Write-Host ''
Write-Host 'LaLa - instalação local' -ForegroundColor White
Write-Host "Pasta: $raiz"
if (-not (Test-Path (Join-Path $fonte 'pyproject.toml')) -or -not (Test-Path (Join-Path $raiz 'gui\jarvis_gui.pyw'))) {
    Aviso 'Não encontro as pastas OpenJarvis e gui ao lado deste arquivo. Extraia o zip inteiro e rode de novo.'
    exit 1
}
if ($raiz.Length -gt 70) {
    Aviso 'O caminho desta pasta é comprido; o Windows pode falhar ao carregar bibliotecas.'
    Aviso 'Recomendo mover a pasta para algo curto, como C:\LaLa, antes de instalar.'
    if (-not (Perguntar 'Continuar mesmo assim?')) { exit 1 }
}

# ---------------------------------------------------------------- 1. requisitos
Titulo '1. Requisitos'
$python = $null
foreach ($tentativa in @(@('py', '-3.12'), @('py', '-3.13'), @('py', '-3.11'), @('python'))) {
    try {
        $exe = $tentativa[0]; $resto = @($tentativa | Select-Object -Skip 1)
        $saida = & $exe @resto -c "import sys, tkinter; print(sys.executable if (3, 10) <= sys.version_info[:2] <= (3, 13) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $saida) { $python = "$saida".Trim(); break }
    } catch { }
}
if ($python) { Certo "Python: $python" }
else { Aviso 'Falta o Python 3.10 a 3.13 (recomendado 3.12), com tkinter. Baixe em https://www.python.org/downloads/windows/' }

$uv = Get-Command uv -ErrorAction SilentlyContinue
if ($uv) { Certo "uv: $($uv.Source)" }
else {
    Aviso 'Falta o uv (instalador de pacotes Python). Instale com o comando oficial abaixo e rode este instalador de novo:'
    Mostrar 'winget install --id astral-sh.uv -e'
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) { Certo "Ollama: $($ollama.Source)" }
else { Aviso 'Falta o Ollama (roda os modelos neste PC). Baixe em https://ollama.com/download e abra-o uma vez.' }

$gpu = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($gpu) { Certo 'Placa NVIDIA encontrada (as respostas ficam bem mais rápidas com ela).' }
else { Aviso 'Não achei placa NVIDIA: funciona, mas as respostas serão lentas. Prefira o modelo leve.' }

if (-not $python -or -not $uv) { Write-Host ''; Aviso 'Instale o que falta acima e rode de novo.'; exit 1 }
if ($SoVerificar) { Write-Host ''; Write-Host 'Só verificação: nada foi instalado.'; exit 0 }

# ---------------------------------------------------------------- 2. ambiente Python
Titulo '2. Ambiente Python do LaLa'
$pronto = $false
if (Test-Path $venvPy) {
    # No PowerShell 5, um programa que escreve no canal de erro derruba o script se a preferência for 'Stop'.
    $ErrorActionPreference = 'SilentlyContinue'
    & $venvPy -c "import openjarvis, pypdf, cryptography" 2>$null
    $pronto = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = 'Stop'
}
if ($pronto) { Certo 'Já está instalado nesta pasta; pulando.' }
else {
    Write-Host '   Cria a pasta OpenJarvis\.venv e baixa as bibliotecas (pypi.org), cerca de 250 MB.'
    Write-Host '   As versões são as travadas no arquivo uv.lock; nada é instalado fora desta pasta.'
    Mostrar "uv sync --frozen --no-dev --python `"$python`"     (dentro de OpenJarvis)"
    Mostrar 'uv pip install pypdf==7.2.0 cryptography==51.0.0   (leitura de PDF na busca em documentos)'
    if (-not (Perguntar 'Instalar agora?')) { Aviso 'Instalação cancelada.'; exit 1 }
    $env:UV_PYTHON_DOWNLOADS = 'never'
    $env:SETUPTOOLS_SCM_PRETEND_VERSION = '1.0.4'   # o pacote vem sem a pasta .git; a versão é informada aqui
    Push-Location $fonte
    try {
        & uv sync --frozen --no-dev --python $python
        if ($LASTEXITCODE -ne 0) { throw 'O uv sync falhou; veja a mensagem acima.' }
        & uv pip install --python $venvPy 'pypdf==7.2.0' 'cryptography==51.0.0'
        if ($LASTEXITCODE -ne 0) { throw 'A instalação do pypdf/cryptography falhou.' }
    } finally { Pop-Location }
    & $venvPy -c "import openjarvis; print('   openjarvis importado de', openjarvis.__file__)"
    if ($LASTEXITCODE -ne 0) { throw 'O ambiente foi criado, mas o openjarvis não importa.' }
    Certo 'Ambiente pronto.'
}

# ---------------------------------------------------------------- 3. configuração
Titulo '3. Configuração (telemetria desligada, só 127.0.0.1)'
$config = Join-Path $dados 'config.toml'
if (Test-Path $config) { Certo "Já existe $config; não mexi. Confira se tem [analytics] enabled = false." }
else {
    New-Item -ItemType Directory -Force $dados | Out-Null
    $texto = @'
# OpenJarvis v1.0.4 - configuração local e mínima.
[engine]
default = "ollama"

[intelligence]
default_model = "qwen3.5:9b-q4_K_M"

[agent]
default_agent = "simple"

[server]
host = "127.0.0.1"
port = 8000

# Telemetria externa: desligada.
[analytics]
enabled = false

[updates]
auto_update = false

[security]
enabled = true
enforce_tool_confirmation = true
ssrf_protection = true
local_engine_bypass = false
local_tool_bypass = false

[skills]
auto_sync = false
sandbox_dangerous = true
'@
    [System.IO.File]::WriteAllText($config, $texto, (New-Object System.Text.UTF8Encoding($false)))
    Certo "Criado $config"
}

# ---------------------------------------------------------------- 4. modelos
Titulo '4. Modelos de linguagem (Ollama)'
if (-not $ollama) { Aviso 'Sem o Ollama não dá para baixar modelos. Instale-o e rode este instalador de novo.' }
else {
    $instalados = ''
    try { $instalados = (& ollama list 2>$null | Out-String) } catch { }
    if (-not $instalados) { Aviso 'O Ollama não respondeu. Abra o Ollama e rode este instalador de novo para baixar os modelos.' }
    else {
        $faltam = @($modelos | Where-Object { $instalados -notmatch [regex]::Escape($_.nome) })
        if (-not $faltam) { Certo 'Os quatro modelos já estão instalados.' }
        else {
            Write-Host '   Faltam estes modelos (somam cerca de 13 GB; pedem uns 8 GB de memória de vídeo para rodar bem):'
            foreach ($m in $faltam) { Write-Host ("     {0,-24} {1}" -f $m.nome, $m.uso) }
            foreach ($m in $faltam) { Mostrar "ollama pull $($m.nome)" }
            if (Perguntar 'Baixar agora? (pode demorar)') {
                foreach ($m in $faltam) {
                    & ollama pull $m.nome
                    if ($LASTEXITCODE -ne 0) { Aviso "Não consegui baixar $($m.nome); tente depois: ollama pull $($m.nome)" }
                }
            } else { Aviso 'Sem os modelos o LaLa abre, mas não responde. Baixe depois com os comandos acima.' }
        }
    }
}

# ---------------------------------------------------------------- 5. voz (opcional)
Titulo '5. Voz: ouvir as respostas e falar pelo microfone (opcional)'
$voz = Join-Path $dados 'voz'
$libs = Join-Path $voz 'libs'
$temVoz = (Test-Path (Join-Path $voz 'pt_BR-faber-medium.onnx')) -and (Test-Path (Join-Path $voz 'whisper-small\model.bin')) -and (Test-Path (Join-Path $libs 'piper'))
if ($temVoz) { Certo 'Voz já instalada; pulando.' }
else {
    Write-Host '   Baixa cerca de 800 MB: bibliotecas (pypi.org) e dois modelos (huggingface.co):'
    Write-Host '     voz brasileira "Faber" do Piper (60 MB) e transcrição Whisper "small" (485 MB).'
    Write-Host "   Tudo vai para $voz e roda só neste PC."
    Mostrar "uv pip install --target `"$libs`" --no-deps onnxruntime piper-tts faster-whisper ctranslate2 tokenizers av huggingface-hub sounddevice cffi pycparser"
    Mostrar 'uv pip install kokoro-onnx==0.6.1     (traz as dependências que essas bibliotecas usam)'
    if (Perguntar 'Instalar a voz agora?') {
        New-Item -ItemType Directory -Force $libs, (Join-Path $voz 'whisper-small') | Out-Null
        & uv pip install --python $venvPy 'kokoro-onnx==0.6.1'
        & uv pip install --python $venvPy --target $libs --no-deps 'onnxruntime==1.32.0' 'piper-tts==1.8.0' `
            'faster-whisper==1.2.1' 'ctranslate2==4.9.1' 'tokenizers==0.23.3' 'av==19.0.2' 'huggingface-hub==2.5.0' `
            'sounddevice==0.5.6' 'cffi==2.1.1' 'pycparser==3.12'
        if ($LASTEXITCODE -ne 0) { Aviso 'As bibliotecas de voz falharam; o resto do LaLa funciona sem elas.' }
        $baixar = @(
            @{ de = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx';      para = 'pt_BR-faber-medium.onnx' },
            @{ de = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx.json'; para = 'pt_BR-faber-medium.onnx.json' },
            @{ de = 'https://huggingface.co/Systran/faster-whisper-small/resolve/main/config.json';    para = 'whisper-small\config.json' },
            @{ de = 'https://huggingface.co/Systran/faster-whisper-small/resolve/main/tokenizer.json'; para = 'whisper-small\tokenizer.json' },
            @{ de = 'https://huggingface.co/Systran/faster-whisper-small/resolve/main/vocabulary.txt'; para = 'whisper-small\vocabulary.txt' },
            @{ de = 'https://huggingface.co/Systran/faster-whisper-small/resolve/main/model.bin';      para = 'whisper-small\model.bin' }
        )
        $ProgressPreference = 'SilentlyContinue'   # sem isto o download fica muito lento no PowerShell 5
        foreach ($b in $baixar) {
            $destino = Join-Path $voz $b.para
            if (Test-Path $destino) { continue }
            Write-Host "   baixando $($b.para) ..."
            try { Invoke-WebRequest -UseBasicParsing -Uri $b.de -OutFile $destino }
            catch { Aviso "Falhou: $($b.de)"; if (Test-Path $destino) { Remove-Item $destino } }
        }
        Certo 'Voz instalada. Na janela: clique em Ouvir, F2 para falar, F3 para conversa contínua.'
    } else { Aviso 'Sem voz por enquanto. Rode este instalador de novo quando quiser instalá-la.' }
}

# ---------------------------------------------------------------- 6. atalho
Titulo '6. Atalho na área de trabalho'
$atalho = Join-Path ([Environment]::GetFolderPath('Desktop')) 'LaLa.lnk'
if (Perguntar "Criar ou atualizar o atalho $atalho ?") {
    $sh = New-Object -ComObject WScript.Shell
    $l = $sh.CreateShortcut($atalho)
    $l.TargetPath = Join-Path $fonte '.venv\Scripts\pythonw.exe'
    $l.Arguments = '"' + (Join-Path $raiz 'gui\jarvis_gui.pyw') + '"'
    $l.WorkingDirectory = $raiz
    $l.IconLocation = Join-Path $raiz 'gui\jarvis.ico'
    $l.Save()
    Certo 'Atalho criado.'
}

Titulo 'Pronto'
Write-Host '   Abra pelo atalho "LaLa" ou pelo arquivo "Abrir LaLa.cmd" desta pasta.'
Write-Host '   Dentro da janela, /ajuda lista os comandos e Ctrl + vírgula abre as Configurações.'
Write-Host '   Se mover esta pasta depois, rode o instalador de novo (o ambiente guarda o caminho).'
Write-Host ''
