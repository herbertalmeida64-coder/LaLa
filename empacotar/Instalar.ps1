# Instalar.ps1 - instala o LaLa (OpenJarvis v1.0.4 + a janela) na pasta onde este arquivo está.
#
# - Não precisa de administrador, não cria serviço, tarefa agendada nem arranque automático.
# - Cada passo que baixa ou instala algo mostra o comando e pergunta antes.
# - Uso:  clique duas vezes em Instalar.cmd      (ou)      .\Instalar.ps1 -SoVerificar
# - Idioma das mensagens: -Idioma pt ou -Idioma en. Sem ele, segue o idioma do Windows (pt* = português, o resto = inglês).
#   Só vale para este instalador: o idioma do LaLa é escolhido pela pessoa no primeiro uso.
# - Perfil: -Perfil Completo (o LaLa inteiro) ou -Perfil DartRAD (o que o DartRAD Studio usa: conversa, código e
#   biblioteca; sem voz, e-mail, controle do PC, navegador, pesquisa na web, peças 3D, planilhas e lembretes).
#   Sem -Perfil, fica o da última instalação nesta pasta (perfil.txt), ou Completo.
# - Modelo de conversa do perfil DartRAD: -Modelo 4b (por omissão), -Modelo 9b (mais fiel) ou -Modelo 2b (leve).
#   Sem ele, pergunta, já com a sugestão tirada da memória de vídeo.
param([switch]$SoVerificar, [ValidateSet('pt', 'en')][string]$Idioma,
      [ValidateSet('Completo', 'DartRAD')][string]$Perfil, [ValidateSet('4b', '9b', '2b')][string]$Modelo)

$ErrorActionPreference = 'Stop'
if (-not $Idioma) { $Idioma = if ((Get-UICulture).Name -like 'pt*') { 'pt' } else { 'en' } }
$raiz = $PSScriptRoot
$fonte = Join-Path $raiz 'OpenJarvis'
$venvPy = Join-Path $fonte '.venv\Scripts\python.exe'
$dados = Join-Path $env:USERPROFILE '.openjarvis'
$arquivoPerfil = Join-Path $raiz 'perfil.txt'
# Ordem: -Perfil explícito; senão DARTRAD_LALA_PERFIL (a escolha do DartRAD Setup, só se for exatamente DartRAD ou
# Completo); senão o perfil.txt da última instalação; senão Completo.
$perfilSetup = $env:DARTRAD_LALA_PERFIL
$perfilSetupIgnorado = $null
if (-not $Perfil -and $null -ne $perfilSetup) {
    if ($perfilSetup -ceq 'DartRAD' -or $perfilSetup -ceq 'Completo') { $Perfil = $perfilSetup }
    else { $perfilSetupIgnorado = $perfilSetup }
}
if (-not $Perfil) {
    $Perfil = 'Completo'
    if ((Test-Path $arquivoPerfil) -and ("$(Get-Content $arquivoPerfil -Raw)".Trim() -eq 'dartrad')) { $Perfil = 'DartRAD' }
}
$dartrad = $Perfil -eq 'DartRAD'
# digest: a que o /api/tags do Ollama mostra (o «ollama list» e o ollama.com mostram os 12 primeiros caracteres): o
# SHA-256 do manifesto publicado no registo, que lista a digest dos pesos, por isso também os cobre. A etiqueta (qwen3:4b) pode passar a apontar para pesos novos quando quem publica a atualiza:
# uma digest diferente dá aviso com as duas e esse modelo não entra no default_model (lala-1-2-1).
$digest9b = '56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90'
$digest2b = '1e2d21a4f03ab9e4a9c1976a4b7e88f21de61d65f2c5485d8fde8942be73f1e7'
$conversa = @{
    '9b' = @{ nome = 'qwen3.5:9b-q4_K_M'; digest = $digest9b; uso = 'conversa, plano, revisão (principal)'; usoEn = 'chat, planning, review (main)' }
    '2b' = @{ nome = 'qwen3.5:2b-q4_K_M'; digest = $digest2b; uso = 'conversa e código (leve)';             usoEn = 'chat and code (light)' }
    # lala-1-1-7 (DECISÃO do Líder, 11/12, pelo banco corrigido): o 4b é o do DartRAD por omissão, 2,5 vezes mais
    # rápido que o 9b; o 9b fica como a opção mais fiel (menos componentes inventados).
    '4b' = @{ nome = 'qwen3:4b'; digest = '359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7'
              uso = 'conversa e código (rápido)'; usoEn = 'chat and code (fast)' }
}
$embedding = @{ nome = 'qwen3-embedding:0.6b'; digest = 'ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d'
                uso = 'busca por significado nos seus documentos'; usoEn = 'meaning-based search in your documents' }
# Opcionais do LaLa completo: a configuração por omissão (build) não os usa; servem a quem os põe no build.json.
$opcionais = @(
    @{ nome = 'qwen3.5:2b-q4_K_M'; digest = $digest2b; uso = 'Maestro (escolhe o caminho; leve)'; usoEn = 'Maestro (picks the path; light)' },
    @{ nome = 'qwen2.5-coder:7b'; digest = 'dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364'
       uso = 'Programador'; usoEn = 'Programmer' }
)

# Msg 'texto em português' 'English text' -> o texto no idioma escolhido. Sem o texto em inglês, vale o mesmo nos dois.
function Msg($pt, $en) { if ($Idioma -eq 'en' -and $en) { return $en } return $pt }
function Titulo($pt, $en) { Write-Host ''; Write-Host "== $(Msg $pt $en) ==" -ForegroundColor Cyan }
function Linha($pt, $en)  { Write-Host (Msg $pt $en) }
function Aviso($pt, $en)  { Write-Host "   $(Msg $pt $en)" -ForegroundColor Yellow }
function Certo($pt, $en)  { Write-Host "   OK  $(Msg $pt $en)" -ForegroundColor Green }
function Perguntar($pt, $en) { return ((Read-Host "   $(Msg $pt $en) $(Msg '[s/N]' '[y/N]')") -match '^(s|sim|y|yes)$') }
function Mostrar($comando, $en) { Write-Host "   > $(Msg $comando $en)" -ForegroundColor DarkGray }

# Memória de vídeo da maior placa, em GB (0 se não der para ler). O registro do Windows tem o valor de 64 bits;
# o Win32_VideoController fica como reserva (para lá de 4 GB ele mostra 4).
function MemoriaDeVideoGB {
    $maior = 0.0
    try {
        Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' `
            -ErrorAction SilentlyContinue | ForEach-Object {
                $q = $_.'HardwareInformation.qwMemorySize'
                if ($q -and [double]$q -gt $maior) { $maior = [double]$q }
            }
    } catch { }
    if ($maior -le 0) {
        try {
            Get-CimInstance Win32_VideoController -ErrorAction SilentlyContinue | ForEach-Object {
                if ([double]$_.AdapterRAM -gt $maior) { $maior = [double]$_.AdapterRAM }
            }
        } catch { }
    }
    return [math]::Round($maior / 1GB, 1)
}

# A sugestão pela placa (perfil DartRAD): 4b com 4 GB de vídeo ou mais; abaixo disso (ou só processador), 2b.
# O 9b nunca é sugerido: escolhe-o quem quer o mais fiel e tem uns 8 GB de vídeo.
function SugestaoDeModelo($gb) { if ($gb -ge 4) { return '4b' } return '2b' }

# lala-1-2-7: sem pasta de área de trabalho (perfil sem Desktop, ou o Windows não a devolve) não há atalho a criar.
# Devolve o caminho do atalho, ou $null para o passo 6 o saltar com um aviso em vez de parar o instalador.
function CaminhoDoAtalho($pastaDesktop) {
    if (-not $pastaDesktop -or -not (Test-Path -LiteralPath $pastaDesktop -PathType Container)) { return $null }
    return Join-Path $pastaDesktop 'LaLa.lnk'
}

# lala-1-2-1: o JSON do /api/tags do Ollama -> @{ 'qwen3:4b' = '<digest em minúsculas, sem sha256:>' }.
# Um JSON vazio ou estragado dá uma tabela vazia (o passo 4 diz então que não conferiu).
function DigestsDasTags($json) {
    $mapa = @{}
    if (-not $json) { return $mapa }
    try { $lido = $json | ConvertFrom-Json } catch { return $mapa }
    foreach ($m in @($lido.models)) {
        if ($m.name -and $m.digest) { $mapa["$($m.name)"] = ("$($m.digest)".ToLower() -replace '^sha256:', '') }
    }
    return $mapa
}

# 'igual', 'diferente' ou 'falta' (o modelo não está no Ollama).
function ConferirDigest($nome, $esperada, $mapa) {
    if (-not $mapa.ContainsKey($nome)) { return 'falta' }
    if ($mapa[$nome] -ceq "$esperada".ToLower()) { return 'igual' }
    return 'diferente'
}

# Só o Ollama local, na mesma morada que o LaLa usa (127.0.0.1:11434); sem resposta devolve ''.
function TagsDoOllama {
    try { return (Invoke-WebRequest -Uri 'http://127.0.0.1:11434/api/tags' -UseBasicParsing -TimeoutSec 10).Content }
    catch { return '' }
}

# Comenta a linha default_model = "<nome>" do config.toml (só o que este instalador acabou de criar), para a
# janela e a ponte não a usarem; devolve $true se mudou alguma coisa.
function TirarDoDefault($arquivo, $nome) {
    $linha = "default_model = `"$nome`""
    $texto = [System.IO.File]::ReadAllText($arquivo)
    if (-not $texto.Contains("`n$linha")) { return $false }
    $texto = $texto.Replace("`n$linha", "`n# $linha   # digest diferente da esperada (lala-1-2-1): confira antes de usar")
    [System.IO.File]::WriteAllText($arquivo, $texto, (New-Object System.Text.UTF8Encoding($false)))
    return $true
}

# Passo 4, depois dos «ollama pull»: confere a digest de cada modelo instalado da lista. Diferente: aviso com as
# duas; se for o modelo de conversa e o config.toml é novo, tira-o do default_model. Em falta: os avisos do pull já
# disseram o que fazer. Não descarrega nada.
function ConferirModelos($lista, $nomeConversa, $arquivoConfig, $configNovo) {
    $mapa = DigestsDasTags (TagsDoOllama)
    if ($mapa.Count -eq 0) {
        Aviso 'Não consegui ler as digests dos modelos no Ollama (127.0.0.1:11434/api/tags); ficaram por conferir.' `
              'Could not read the model digests from Ollama (127.0.0.1:11434/api/tags); they were not checked.'
        return
    }
    $vistos = @{}
    foreach ($m in @($lista)) {
        if ($vistos.ContainsKey($m.nome)) { continue }
        $vistos[$m.nome] = $true
        $estado = ConferirDigest $m.nome $m.digest $mapa
        if ($estado -eq 'igual') { Certo "Digest conferida: $($m.nome)" "Digest checked: $($m.nome)" }
        elseif ($estado -eq 'diferente') {
            Aviso "A digest de $($m.nome) não é a esperada: pode ser uma versão nova publicada com a mesma etiqueta, ou outro ficheiro." `
                  "The digest of $($m.nome) is not the expected one: it may be a new version published under the same tag, or another file."
            Aviso "  esperada: $($m.digest)" "  expected: $($m.digest)"
            Aviso "  instalada: $($mapa[$m.nome])" "  installed: $($mapa[$m.nome])"
            if ($m.nome -eq $nomeConversa) {
                if ($configNovo -and (TirarDoDefault $arquivoConfig $m.nome)) {
                    Aviso "Tirei-o do default_model do $arquivoConfig; a janela e a ponte escolhem pela placa entre os modelos instalados." `
                          "I took it out of the default_model of $arquivoConfig; the window and the bridge pick by the card among the installed models."
                } else {
                    Aviso "Confira o default_model do $arquivoConfig antes de o usar." `
                          "Check the default_model of $arquivoConfig before using it."
                }
            }
        }
    }
}

Write-Host ''
Write-Host (Msg 'LaLa - instalação local' 'LaLa - local installation') -ForegroundColor White
Linha "Pasta: $raiz" "Folder: $raiz"
if (-not (Test-Path (Join-Path $fonte 'pyproject.toml')) -or -not (Test-Path (Join-Path $raiz 'gui\jarvis_gui.pyw'))) {
    Aviso 'Não encontro as pastas OpenJarvis e gui ao lado deste arquivo. Extraia o zip inteiro e rode de novo.' `
          'Cannot find the OpenJarvis and gui folders next to this file. Extract the whole zip and run it again.'
    exit 1
}
if ($raiz.Length -gt 70) {
    Aviso 'O caminho desta pasta é comprido; o Windows pode falhar ao carregar bibliotecas.' `
          'This folder path is long; Windows may fail to load libraries.'
    Aviso 'Recomendo mover a pasta para algo curto, como C:\LaLa, antes de instalar.' `
          'I recommend moving the folder to a short path, such as C:\LaLa, before installing.'
    if (-not (Perguntar 'Continuar mesmo assim?' 'Continue anyway?')) { exit 1 }
}

# ---------------------------------------------------------------- 1. requisitos
Titulo '1. Requisitos' '1. Requirements'
# Só o Python 3.12 ou 3.13, pedidos pelo nome ao lançador "py": as bibliotecas com hash (e a voz) só existem
# para estas versões. Nunca o primeiro "python" do PATH.
$python = $null
foreach ($versao in '3.12', '3.13') {
    try {
        $saida = & py "-$versao" -c "import sys, tkinter; print(sys.executable if sys.version_info[:2] in ((3, 12), (3, 13)) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $saida) { $python = "$saida".Trim(); break }
    } catch { }
}
if ($python) { Certo "Python: $python" }
else {
    Aviso 'Falta o Python 3.12 (ou 3.13), com tkinter e o lançador "py". O LaLa não usa outras versões.' `
          'Python 3.12 (or 3.13) with tkinter and the "py" launcher is missing. LaLa does not use other versions.'
    Aviso 'Baixe o 3.12 em https://www.python.org/downloads/windows/ (a instalação padrão já traz tkinter e py).' `
          'Download 3.12 from https://www.python.org/downloads/windows/ (the default install includes tkinter and py).'
}

$uv = Get-Command uv -ErrorAction SilentlyContinue
if ($uv) { Certo "uv: $($uv.Source)" }
else {
    Aviso 'Falta o uv (instalador de pacotes Python). Instale com o comando oficial abaixo e rode este instalador de novo:' `
          'uv (the Python package installer) is missing. Install it with the official command below and run this installer again:'
    Mostrar 'winget install --id astral-sh.uv -e'
}

$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if ($ollama) { Certo "Ollama: $($ollama.Source)" }
else {
    Aviso 'Falta o Ollama (roda os modelos neste PC). Baixe em https://ollama.com/download e abra-o uma vez.' `
          'Ollama (runs the models on this PC) is missing. Download it from https://ollama.com/download and open it once.'
}

$gpu = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($gpu) { Certo 'Placa NVIDIA encontrada (as respostas ficam bem mais rápidas com ela).' 'NVIDIA graphics card found (answers are much faster with it).' }
else { Aviso 'Não achei placa NVIDIA: funciona, mas as respostas serão lentas. Prefira o modelo leve.' 'No NVIDIA graphics card found: it works, but answers will be slow. Prefer the light model.' }

if ($null -ne $perfilSetupIgnorado) {
    Aviso "Ignorei DARTRAD_LALA_PERFIL=`"$perfilSetupIgnorado`": só vale DartRAD ou Completo." `
          "Ignored DARTRAD_LALA_PERFIL=`"$perfilSetupIgnorado`": only DartRAD or Completo are valid."
}
if ($dartrad) { Certo 'Perfil: LaLa para o DartRAD Studio (sem voz e sem as funções que não são do IDE).' `
                      'Profile: LaLa for DartRAD Studio (no voice and none of the features the IDE does not use).' }
else { Certo 'Perfil: LaLa completo.' 'Profile: full LaLa.' }
$vram = MemoriaDeVideoGB
$sugerido = SugestaoDeModelo $vram
if ($vram -gt 0) { Certo "Memória de vídeo: $vram GB" "Video memory: $vram GB" }
else { Aviso 'Não consegui ler a memória de vídeo; conto só com o processador.' 'Could not read the video memory; assuming the processor only.' }
if ($dartrad) {
    Linha "   Modelo de conversa sugerido para esta placa: $($conversa[$sugerido].nome)" `
          "   Chat model suggested for this card: $($conversa[$sugerido].nome)"
}

if (-not $python -or -not $uv) { Write-Host ''; Aviso 'Instale o que falta acima e rode de novo.' 'Install what is missing above and run again.'; exit 1 }
if ($SoVerificar) { Write-Host ''; Linha 'Só verificação: nada foi instalado.' 'Check only: nothing was installed.'; exit 0 }

# Modelo de conversa: o LaLa completo usa o 9b; o perfil DartRAD pergunta, com a sugestão da placa.
$escolha = '9b'
if ($dartrad) {
    if ($Modelo) { $escolha = $Modelo }
    else {
        Linha '   Modelo de conversa e código do LaLa para o DartRAD:' '   Chat and code model of LaLa for DartRAD:'
        Linha '     [1] qwen3:4b    rápido; uns 4 GB de memória de vídeo (2,5 GB em disco)' `
              '     [1] qwen3:4b    fast; about 4 GB of video memory (2.5 GB on disk)'
        Linha '     [2] qwen3.5:9b  mais fiel (inventa menos componentes), 2,5 vezes mais lento; uns 8 GB de vídeo (6,6 GB em disco)' `
              '     [2] qwen3.5:9b  more faithful (invents fewer components), 2.5 times slower; about 8 GB of video memory (6.6 GB on disk)'
        Linha '     [3] qwen3.5:2b  leve; roda só no processador (1,9 GB em disco)' `
              '     [3] qwen3.5:2b  light; runs on the processor only (1.9 GB on disk)'
        $numero = if ($sugerido -eq '4b') { '1' } else { '3' }
        $r = Read-Host "   $(Msg "Qual? [1/2/3] (Enter = $numero, o sugerido)" "Which one? [1/2/3] (Enter = $numero, the suggested one)")"
        $escolha = if ($r -eq '1') { '4b' } elseif ($r -eq '2') { '9b' } elseif ($r -eq '3') { '2b' } else { $sugerido }
    }
    Certo "Modelo de conversa: $($conversa[$escolha].nome)" "Chat model: $($conversa[$escolha].nome)"
}
$modelos = @($conversa[$escolha], $embedding)

# ---------------------------------------------------------------- 2. ambiente Python
Titulo '2. Ambiente Python do LaLa' '2. LaLa Python environment'
$pronto = $false
if (Test-Path $venvPy) {
    # No PowerShell 5, um programa que escreve no canal de erro derruba o script se a preferência for 'Stop'.
    $ErrorActionPreference = 'SilentlyContinue'
    & $venvPy -c "import openjarvis, pypdf, cryptography" 2>$null
    $pronto = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = 'Stop'
}
if ($pronto) { Certo 'Já está instalado nesta pasta; pulando.' 'Already installed in this folder; skipping.' }
else {
    Linha '   Cria a pasta OpenJarvis\.venv e baixa as bibliotecas (pypi.org), cerca de 250 MB.' `
          '   Creates the OpenJarvis\.venv folder and downloads the libraries (pypi.org), about 250 MB.'
    Linha '   As versões são as travadas no arquivo uv.lock; nada é instalado fora desta pasta.' `
          '   The versions are the ones pinned in uv.lock; nothing is installed outside this folder.'
    Mostrar "uv sync --frozen --no-dev --python `"$python`"     (dentro de OpenJarvis)" `
            "uv sync --frozen --no-dev --python `"$python`"     (inside OpenJarvis)"
    Mostrar 'uv pip install --no-deps --require-hashes -r requisitos-pdf.txt   (pypdf e cryptography: leitura de PDF na busca em documentos)' `
            'uv pip install --no-deps --require-hashes -r requisitos-pdf.txt   (pypdf and cryptography: PDF reading for document search)'
    Mostrar 'uv pip install manifold3d==3.5.5   (peças para impressão 3D: /peca)' `
            'uv pip install manifold3d==3.5.5   (3D-printed parts: /part)'
    if (-not (Perguntar 'Instalar agora?' 'Install now?')) { Aviso 'Instalação cancelada.' 'Installation canceled.'; exit 1 }
    $env:UV_PYTHON_DOWNLOADS = 'never'
    $env:SETUPTOOLS_SCM_PRETEND_VERSION = '1.0.4'   # o pacote vem sem a pasta .git; a versão é informada aqui
    Push-Location $fonte
    try {
        & uv sync --frozen --no-dev --python $python
        if ($LASTEXITCODE -ne 0) { throw (Msg 'O uv sync falhou; veja a mensagem acima.' 'uv sync failed; see the message above.') }
        # pypdf e cryptography com versões e hashes fixos (o cffi de que o cryptography precisa já vem no uv.lock)
        & uv pip install --python $venvPy --no-deps --require-hashes -r (Join-Path $raiz 'requisitos-pdf.txt')
        if ($LASTEXITCODE -ne 0) { throw (Msg 'A instalação do pypdf/cryptography falhou.' 'Installing pypdf/cryptography failed.') }
        # Correções de segurança das dependências do OpenJarvis e a manifold3d (peças 3D), versões e hashes fixos
        # em requisitos-ambiente.txt: o uv recusa qualquer arquivo diferente do publicado.
        & uv pip install --python $venvPy --no-deps --require-hashes -r (Join-Path $raiz 'requisitos-ambiente.txt')
        if ($LASTEXITCODE -ne 0) { Aviso 'As atualizações de segurança/manifold3d falharam; o LaLa funciona, mas fica com as versões antigas.' `
                                         'The security updates/manifold3d failed; LaLa works, but keeps the older versions.' }
    } finally { Pop-Location }
    $importado = Msg 'openjarvis importado de' 'openjarvis imported from'
    & $venvPy -c "import openjarvis; print('   $importado', openjarvis.__file__)"
    if ($LASTEXITCODE -ne 0) { throw (Msg 'O ambiente foi criado, mas o openjarvis não importa.' 'The environment was created, but openjarvis does not import.') }
    Certo 'Ambiente pronto.' 'Environment ready.'
}

# ---------------------------------------------------------------- 3. configuração
Titulo '3. Configuração (telemetria desligada, só 127.0.0.1)' '3. Configuration (telemetry off, 127.0.0.1 only)'
$config = Join-Path $dados 'config.toml'
$configCriado = $false
if (Test-Path $config) {
    Certo "Já existe $config; não mexi. Confira se tem [analytics] enabled = false." `
          "$config already exists; left it unchanged. Check that it has [analytics] enabled = false."
}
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
    $texto = $texto.Replace('default_model = "qwen3.5:9b-q4_K_M"', "default_model = `"$($conversa[$escolha].nome)`"")
    [System.IO.File]::WriteAllText($config, $texto, (New-Object System.Text.UTF8Encoding($false)))
    $configCriado = $true
    Certo "Criado $config" "Created $config"
}
if ((Test-Path $config) -and -not (Select-String -Path $config -SimpleMatch "default_model = `"$($conversa[$escolha].nome)`"" -Quiet)) {
    Aviso "O $config já existia e usa outro modelo por omissão; para usar $($conversa[$escolha].nome), mude o default_model nele." `
          "$config already existed and uses another default model; to use $($conversa[$escolha].nome), change its default_model."
}
[System.IO.File]::WriteAllText($arquivoPerfil, $Perfil.ToLower(), (New-Object System.Text.UTF8Encoding($false)))
Certo "Perfil gravado em $arquivoPerfil" "Profile saved to $arquivoPerfil"

# ---------------------------------------------------------------- 4. modelos
Titulo '4. Modelos de linguagem (Ollama)' '4. Language models (Ollama)'
if (-not $ollama) {
    Aviso 'Sem o Ollama não dá para baixar modelos. Instale-o e rode este instalador de novo.' `
          'Without Ollama the models cannot be downloaded. Install it and run this installer again.'
}
else {
    $instalados = ''
    try { $instalados = (& ollama list 2>$null | Out-String) } catch { }
    if (-not $instalados) {
        Aviso 'O Ollama não respondeu. Abra o Ollama e rode este instalador de novo para baixar os modelos.' `
              'Ollama did not respond. Open Ollama and run this installer again to download the models.'
    }
    else {
        $faltam = @($modelos | Where-Object { $instalados -notmatch [regex]::Escape($_.nome) })
        if (-not $faltam) { Certo 'Os modelos necessários já estão instalados.' 'The required models are already installed.' }
        else {
            Linha "   Faltam estes modelos (conversa e busca nos documentos; o de conversa: $($conversa[$escolha].nome)):" `
                  "   These models are missing (chat and document search; the chat one: $($conversa[$escolha].nome)):"
            foreach ($m in $faltam) { Write-Host ("     {0,-24} {1}" -f $m.nome, (Msg $m.uso $m.usoEn)) }
            foreach ($m in $faltam) { Mostrar "ollama pull $($m.nome)" }
            if (Perguntar 'Baixar agora? (pode demorar)' 'Download now? (this may take a while)') {
                foreach ($m in $faltam) {
                    & ollama pull $m.nome
                    if ($LASTEXITCODE -ne 0) {
                        Aviso "Não consegui baixar $($m.nome); tente depois: ollama pull $($m.nome)" `
                              "Could not download $($m.nome); try again later: ollama pull $($m.nome)"
                    }
                }
            } else {
                Aviso 'Sem os modelos o LaLa abre, mas não responde. Baixe depois com os comandos acima.' `
                      'Without the models LaLa opens but does not answer. Download them later with the commands above.'
            }
        }
        # Opcionais: só no LaLa completo e só se a pessoa quiser (o build por omissão não os usa).
        $faltamOpc = @($opcionais | Where-Object { $instalados -notmatch [regex]::Escape($_.nome) })
        if (-not $dartrad -and $faltamOpc) {
            Linha '   Modelos opcionais (cerca de 6,6 GB): só servem se você os puser num papel do build.json.' `
                  '   Optional models (about 6.6 GB): only useful if you assign them to a role in build.json.'
            foreach ($m in $faltamOpc) { Write-Host ("     {0,-24} {1}" -f $m.nome, (Msg $m.uso $m.usoEn)) }
            foreach ($m in $faltamOpc) { Mostrar "ollama pull $($m.nome)" }
            if (Perguntar 'Baixar também os opcionais?' 'Download the optional ones too?') {
                foreach ($m in $faltamOpc) {
                    & ollama pull $m.nome
                    if ($LASTEXITCODE -ne 0) {
                        Aviso "Não consegui baixar $($m.nome); tente depois: ollama pull $($m.nome)" `
                              "Could not download $($m.nome); try again later: ollama pull $($m.nome)"
                    }
                }
            }
        }
        $aConferir = if ($dartrad) { $modelos } else { $modelos + $opcionais }
        ConferirModelos $aConferir $conversa[$escolha].nome $config $configCriado
    }
}

# ---------------------------------------------------------------- 5. voz (opcional)
Titulo '5. Voz: ouvir as respostas e falar pelo microfone (opcional)' '5. Voice: hear the answers and speak through the microphone (optional)'
$voz = Join-Path $dados 'voz'
$libs = Join-Path $voz 'libs'
$temVoz = (Test-Path (Join-Path $voz 'pt_BR-faber-medium.onnx')) -and (Test-Path (Join-Path $voz 'whisper-small\model.bin')) -and (Test-Path (Join-Path $libs 'piper'))
if ($dartrad) { Certo 'Perfil DartRAD: sem voz (nada a instalar).' 'DartRAD profile: no voice (nothing to install).' }
elseif ($temVoz) { Certo 'Voz já instalada; pulando.' 'Voice already installed; skipping.' }
else {
    Linha '   Baixa cerca de 800 MB: bibliotecas (pypi.org) e dois modelos (huggingface.co):' `
          '   Downloads about 800 MB: libraries (pypi.org) and two models (huggingface.co):'
    Linha '     voz brasileira "Faber" do Piper (60 MB) e transcrição Whisper "small" (485 MB).' `
          '     the Brazilian Portuguese Piper voice "Faber" (60 MB) and the Whisper "small" transcription model (485 MB).'
    Linha "   Tudo vai para $voz e roda só neste PC." "   Everything goes to $voz and runs only on this PC."
    Mostrar "uv pip install --target `"$libs`" --no-deps --require-hashes -r requisitos-voz.txt     (onnxruntime, piper-tts, faster-whisper ...)"
    if (Perguntar 'Instalar a voz agora?' 'Install the voice now?') {
        New-Item -ItemType Directory -Force $libs, (Join-Path $voz 'whisper-small') | Out-Null
        # versões e hashes fixos em requisitos-voz.txt: as 10 bibliotecas de voz e as 3 dependências delas que o
        # ambiente do OpenJarvis não traz (flatbuffers, protobuf, pathvalidate)
        & uv pip install --python $venvPy --target $libs --no-deps --require-hashes -r (Join-Path $raiz 'requisitos-voz.txt')
        if ($LASTEXITCODE -ne 0) { Aviso 'As bibliotecas de voz falharam; o resto do LaLa funciona sem elas.' 'The voice libraries failed; the rest of LaLa works without them.' }
        # Commits fixos do Hugging Face e SHA-256 de cada ficheiro: grava em .baixando e só renomeia se conferir.
        # Uma descarga cortada ou diferente apaga-se e repete-se uma vez; nunca se aceita.
        $piper = 'https://huggingface.co/rhasspy/piper-voices/resolve/b955d4c0b44d917ff51af8cd5710545f874ccc54/pt/pt_BR/faber/medium'
        $whisper = 'https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120'
        $baixar = @(
            @{ de = "$piper/pt_BR-faber-medium.onnx";      para = 'pt_BR-faber-medium.onnx';      sha = '75E913EB463DB0B6AC7DDF68D3E4C9AC19ACE36DC3B710A81039B448352B8FFC' },
            @{ de = "$piper/pt_BR-faber-medium.onnx.json"; para = 'pt_BR-faber-medium.onnx.json'; sha = '6B6801319E5A70AA4D75C63343515F55D1CD671ECD1AC511586BC16216812261' },
            @{ de = "$whisper/config.json";    para = 'whisper-small\config.json';    sha = 'B55496AC7940A7AE47D2C01EAB40EDFD8701FEEC1229D9CCE3B40014383FB828' },
            @{ de = "$whisper/tokenizer.json"; para = 'whisper-small\tokenizer.json'; sha = 'FB7B63191E9BB045082C79FD742A3106A12C99513AB30DF4A0D47FA6CB6FD0AB' },
            @{ de = "$whisper/vocabulary.txt"; para = 'whisper-small\vocabulary.txt'; sha = '34CE3FE1C5041027B3F8D42912270993F986DBC4BB34CF27F951E34A1E453913' },
            @{ de = "$whisper/model.bin";      para = 'whisper-small\model.bin';      sha = '3E305921506D8872816023E4C273E75D2419FB89B24DA97B4FE7BCE14170D671' }
        )
        $ProgressPreference = 'SilentlyContinue'   # sem isto o download fica muito lento no PowerShell 5
        $falhas = 0
        foreach ($b in $baixar) {
            $destino = Join-Path $voz $b.para
            if ((Test-Path $destino) -and ((Get-FileHash $destino -Algorithm SHA256).Hash -eq $b.sha)) { continue }
            $temp = "$destino.baixando"
            $certo = $false
            foreach ($tentativa in 1, 2) {
                Linha "   baixando $($b.para) ($tentativa/2) ..." "   downloading $($b.para) ($tentativa/2) ..."
                try {
                    Invoke-WebRequest -UseBasicParsing -Uri $b.de -OutFile $temp
                    if ((Get-FileHash $temp -Algorithm SHA256).Hash -eq $b.sha) {
                        Move-Item -Force $temp $destino
                        $certo = $true
                        break
                    }
                    Aviso "   $($b.para) não confere com o original; apagado." "   $($b.para) does not match the original; deleted."
                } catch {
                    Aviso "   Falhou: $($b.de)" "   Failed: $($b.de)"
                }
                if (Test-Path $temp) { Remove-Item -Force $temp }
            }
            if (-not $certo) { $falhas++ }
        }
        if ($falhas -gt 0) {
            Aviso "A voz não ficou completa ($falhas ficheiro(s) em falta). Rode o instalador de novo para tentar outra vez." `
                  "The voice is not complete ($falhas file(s) missing). Run the installer again to retry."
        } else {
        Certo 'Voz instalada. Na janela: clique em Ouvir, F2 para falar, F3 para conversa contínua.' `
              'Voice installed. In the window: click Listen, F2 to speak, F3 for continuous conversation.'
        }
    } else {
        Aviso 'Sem voz por enquanto. Rode este instalador de novo quando quiser instalá-la.' `
              'No voice for now. Run this installer again whenever you want to install it.'
    }
}
# Voz em inglês (opcional): só o modelo; as bibliotecas são as mesmas da voz brasileira.
# LJ Speech: conjunto de dados de domínio público, treinada do zero (cartão do modelo em rhasspy/piper-voices).
$vozEn = Join-Path $voz 'en_US-ljspeech-medium.onnx'
$hashVozEn = '6F52A751E2349ABE7A76735EB09DC1875298C77EA2342FFD2FEF79FF81B87F22'
if ($dartrad) { }
elseif (Test-Path $vozEn) { Certo 'Voz em inglês já instalada; pulando.' 'English voice already installed; skipping.' }
elseif (Test-Path (Join-Path $libs 'piper')) {
    Linha '   Voz em inglês, para ler as respostas com o LaLa em inglês: "LJ Speech" do Piper (64 MB, huggingface.co).' `
          '   English voice, to read answers aloud when LaLa is in English: Piper "LJ Speech" (64 MB, huggingface.co).'
    $baseEn = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/medium'
    Mostrar "Invoke-WebRequest $baseEn/en_US-ljspeech-medium.onnx"
    Mostrar "Invoke-WebRequest $baseEn/en_US-ljspeech-medium.onnx.json"
    if (Perguntar 'Baixar a voz em inglês?' 'Download the English voice?') {
        $ProgressPreference = 'SilentlyContinue'
        try {
            Invoke-WebRequest -UseBasicParsing -Uri "$baseEn/en_US-ljspeech-medium.onnx.json" -OutFile "$vozEn.json"
            Invoke-WebRequest -UseBasicParsing -Uri "$baseEn/en_US-ljspeech-medium.onnx" -OutFile "$vozEn.baixando"
            if ((Get-FileHash "$vozEn.baixando" -Algorithm SHA256).Hash -eq $hashVozEn) {
                Move-Item "$vozEn.baixando" $vozEn
                Certo 'Voz em inglês instalada.' 'English voice installed.'
            } else {
                Remove-Item "$vozEn.baixando", "$vozEn.json" -ErrorAction SilentlyContinue
                Aviso 'A voz em inglês baixada não confere com o original; nada foi instalado.' `
                      'The downloaded English voice does not match the original; nothing was installed.'
            }
        } catch {
            Remove-Item "$vozEn.baixando", "$vozEn.json" -ErrorAction SilentlyContinue
            Aviso "Falhou: $baseEn" "Failed: $baseEn"
        }
    }
}

# ---------------------------------------------------------------- 6. atalho
Titulo '6. Atalho na área de trabalho' '6. Desktop shortcut'
$atalho = CaminhoDoAtalho ([Environment]::GetFolderPath('Desktop'))
if (-not $atalho) {
    Aviso 'Não encontrei a pasta da área de trabalho; sem atalho. Abra pelo arquivo "Abrir LaLa.cmd" desta pasta.' `
          'Could not find the desktop folder; no shortcut. Open it from the "Abrir LaLa.cmd" file in this folder.'
} elseif (Perguntar "Criar ou atualizar o atalho $atalho ?" "Create or update the shortcut $atalho ?") {
    $sh = New-Object -ComObject WScript.Shell
    $l = $sh.CreateShortcut($atalho)
    $l.TargetPath = Join-Path $fonte '.venv\Scripts\pythonw.exe'
    $l.Arguments = '"' + (Join-Path $raiz 'gui\jarvis_gui.pyw') + '"'
    $l.WorkingDirectory = $raiz
    $l.IconLocation = Join-Path $raiz 'gui\jarvis.ico'
    $l.Save()
    Certo 'Atalho criado.' 'Shortcut created.'
}

Titulo 'Pronto' 'Done'
Linha '   Abra pelo atalho "LaLa" ou pelo arquivo "Abrir LaLa.cmd" desta pasta.' `
      '   Open it from the "LaLa" shortcut or from the "Abrir LaLa.cmd" file in this folder.'
Linha '   Na primeira vez, o LaLa pergunta o idioma (Português ou English); dá para trocar depois nas Configurações.' `
      '   The first time, LaLa asks which language to use (Português or English); you can change it later in Settings.'
Linha '   Dentro da janela, /ajuda lista os comandos e Ctrl + vírgula abre as Configurações.' `
      '   In the window, /help lists the commands and Ctrl + comma opens Settings.'
Linha '   Se mover esta pasta depois, rode o instalador de novo (o ambiente guarda o caminho).' `
      '   If you move this folder later, run the installer again (the environment stores the path).'
Write-Host ''
