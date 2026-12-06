# jarvis-local.ps1 — arranca o OpenJarvis v1.0.4 em modo 100% local.
#
# Uso:  .\jarvis-local.ps1 ask "pergunta"
#       .\jarvis-local.ps1 chat
#       .\jarvis-local.ps1 doctor
#
# As variáveis valem só para este processo; nada é gravado no sistema.

# Bloqueia comandos que o plano de instalação exclui.
$bloqueados = @('mine', 'pearl', 'connect', 'serve', 'start', 'restart', 'gateway', 'host',
                'tunnel', 'self-update', 'scheduler', 'quickstart', '_bootstrap')
$sub = $args | Where-Object { $_ -notlike '-*' } | Select-Object -First 1
if ($sub -and ($bloqueados -contains $sub)) {
    Write-Error "Comando '$sub' bloqueado por este script (ver INSTALACAO.md)."
    exit 2
}
if (($args -contains 'skill') -and (($args -contains 'sync') -or ($args -contains 'install') -or ($args -contains 'update'))) {
    Write-Error "Instalar/sincronizar skills: bloqueado por este script (ver INSTALACAO.md)."
    exit 2
}

# O motor "nim" sonda https://integrate.api.nvidia.com em cada `ask`/`doctor`.
# Apontá-lo para uma porta local morta mantém tudo em localhost.
$env:NIM_HOST = 'http://127.0.0.1:9'

# Sem consulta ao pypi.org por novas versões.
$env:OPENJARVIS_NO_UPDATE_CHECK = '1'

# Sem efeito na v1.0.4 (o código não as lê), mas ficam definidas para versões futuras.
$env:DO_NOT_TRACK = '1'
$env:OPENJARVIS_NO_ANALYTICS = '1'

# Bibliotecas da Hugging Face instaladas como dependência: sem rede nem telemetria.
$env:HF_HUB_OFFLINE = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'

$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONWARNINGS = 'ignore'

# Chama o ponto de entrada pelo python.exe do ambiente: o jarvis.exe guarda o caminho absoluto da pasta
# onde foi criado e deixa de funcionar quando a instalação muda de lugar.
& (Join-Path $PSScriptRoot 'OpenJarvis\.venv\Scripts\python.exe') -c "import sys; from openjarvis.cli import main; sys.argv[0] = 'jarvis'; sys.exit(main())" @args
exit $LASTEXITCODE
