# montar.ps1 - monta o pacote de instalação do LaLa para enviar a outra pessoa.
# Saída: dist\LaLa-Setup\ e dist\LaLa-Setup-AAAAMMDD.zip. Não inclui dados pessoais, .venv, modelos nem APK.
$ErrorActionPreference = 'Stop'
$raiz = Split-Path $PSScriptRoot
$saida = Join-Path $raiz 'dist\LaLa-Setup'
$zip = Join-Path $raiz ("dist\LaLa-Setup-{0:yyyyMMdd}.zip" -f (Get-Date))

if (Test-Path $saida) { Remove-Item -Recurse -Force $saida }
New-Item -ItemType Directory -Force $saida | Out-Null

# Código do OpenJarvis: só o necessário para instalar (sem .venv, .git, app de desktop, testes e documentação).
# As pastas grandes saem pelo caminho completo (só as do topo): há pastas "tests" e "examples" dentro de src e configs que fazem parte do programa.
$oj = Join-Path $raiz 'OpenJarvis'
$fora = @('.venv', '.git', '.github', 'desktop', 'frontend', 'tests', 'docs', 'assets', 'examples', 'target') | ForEach-Object { Join-Path $oj $_ }
robocopy $oj (Join-Path $saida 'OpenJarvis') /E /XD @fora node_modules __pycache__ .pytest_cache .ruff_cache `
    /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw 'Falha ao copiar o OpenJarvis.' }

robocopy (Join-Path $raiz 'gui') (Join-Path $saida 'gui') /E /XD __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
robocopy (Join-Path $raiz 'ponte') (Join-Path $saida 'ponte') /E /XD __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item (Join-Path $raiz 'Abrir LaLa.cmd'), (Join-Path $raiz 'LaLa remoto.cmd'), (Join-Path $raiz 'jarvis-local.ps1') $saida
Copy-Item (Join-Path $PSScriptRoot 'Instalar.cmd'), (Join-Path $PSScriptRoot 'LEIA-ME.md') $saida
# Licença (Apache 2.0 do OpenJarvis) e requisitos com hash usados pelo Instalar.ps1
Copy-Item (Join-Path $PSScriptRoot 'NOTICE.txt'), (Join-Path $PSScriptRoot 'THIRD-PARTY.txt'), `
    (Join-Path $PSScriptRoot 'requisitos-ambiente.txt'), (Join-Path $PSScriptRoot 'requisitos-voz.txt'), `
    (Join-Path $PSScriptRoot 'requisitos-pdf.txt') $saida
# LICENSE (Apache 2.0 do LaLa) e NOTICE da raiz do projeto: sem eles o pacote não sai.
foreach ($nome in 'LICENSE', 'NOTICE') {
    $origem = Join-Path $raiz $nome
    if (-not (Test-Path $origem)) { throw "Falta o $nome na raiz do projeto ($raiz)." }
    Copy-Item $origem $saida
}

# Os .ps1 vão com BOM: o PowerShell 5 do Windows lê acentos errado sem ele.
$bom = New-Object System.Text.UTF8Encoding($true)
foreach ($nome in 'Instalar.ps1') {
    [System.IO.File]::WriteAllText((Join-Path $saida $nome), [System.IO.File]::ReadAllText((Join-Path $PSScriptRoot $nome)), $bom)
}
$local = Join-Path $saida 'jarvis-local.ps1'
[System.IO.File]::WriteAllText($local, [System.IO.File]::ReadAllText($local).Replace('INSTALACAO.md', 'LEIA-ME.md'), $bom)

# O INSTALACAO.md não vai no pacote: a mensagem de erro do atalho aponta para o instalador.
$abrir = Join-Path $saida 'Abrir LaLa.cmd'
$t = [System.IO.File]::ReadAllText($abrir)
$t = [regex]::Replace($t, 'echo Ve a sec[^\r\n]*', 'echo Rode o Instalar.cmd desta pasta.')
[System.IO.File]::WriteAllText($abrir, $t, (New-Object System.Text.ASCIIEncoding))

# Trava: nada pessoal pode ir no pacote. Nomes privados extras (clientes, projetos), um por linha, ficam em
# empacotar\nomes-privados.txt: arquivo local, fora do repositório e do pacote. Linhas com # são comentários.
$usuario = [regex]::Escape($env:USERNAME)
$padrao = "\\Users\\$usuario|$usuario@|brave_chave\.txt\s*=|ponte_token\s*="
$privados = Join-Path $PSScriptRoot 'nomes-privados.txt'
if (Test-Path $privados) {
    $nomes = @(Get-Content $privados -Encoding UTF8 | ForEach-Object { $_.Trim() } |
        Where-Object { $_ -and -not $_.StartsWith('#') } | ForEach-Object { [regex]::Escape($_) })
    if ($nomes.Count -gt 0) { $padrao += '|' + ($nomes -join '|') }
}
$suspeitos = Get-ChildItem $saida -Recurse -File | Where-Object { $_.FullName -notlike '*\OpenJarvis\*' } |
    Select-String -Pattern $padrao -List
$proibidos = Get-ChildItem $saida -Recurse -File -Include *.apk, *.db, *.sqlite, *.onnx, brave_chave.txt, ponte_token.txt, MEMORY.md, USER.md, SOUL.md
if ($suspeitos -or $proibidos) {
    $suspeitos | ForEach-Object { Write-Host "PESSOAL? $($_.Path):$($_.LineNumber): $($_.Line.Trim())" -ForegroundColor Red }
    $proibidos | ForEach-Object { Write-Host "NAO DEVIA ESTAR: $($_.FullName)" -ForegroundColor Red }
    throw 'O pacote tem conteúdo que não devia ir. Nada foi compactado.'
}

if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path $saida -DestinationPath $zip -CompressionLevel Optimal
$arquivos = (Get-ChildItem $saida -Recurse -File | Measure-Object Length -Sum)
"Pacote: {0} arquivos, {1:N1} MB" -f $arquivos.Count, ($arquivos.Sum / 1MB)
"Zip:    {0} ({1:N1} MB)" -f $zip, ((Get-Item $zip).Length / 1MB)
