@echo off
rem Abre a janela de conversa do OpenJarvis local (sem consola).
rem As variaveis de modo local sao definidas dentro de gui\jarvis_gui.pyw.
if not exist "%~dp0OpenJarvis\.venv\Scripts\pythonw.exe" (
    echo Nao encontro o ambiente virtual em "%~dp0OpenJarvis\.venv".
    echo Ve a seccao "Mover a instalacao" do INSTALACAO.md.
    pause
    exit /b 1
)
start "" "%~dp0OpenJarvis\.venv\Scripts\pythonw.exe" "%~dp0gui\jarvis_gui.pyw"
