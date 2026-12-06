@echo off
rem Liga a ponte local do LaLa para a app Android (so em 127.0.0.1).
rem Fechar esta janela desliga o acesso remoto.
title LaLa remoto
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
if not exist "%~dp0OpenJarvis\.venv\Scripts\python.exe" (
    echo Nao encontro o ambiente virtual em "%~dp0OpenJarvis\.venv".
    pause
    exit /b 1
)
"%~dp0OpenJarvis\.venv\Scripts\python.exe" -W ignore "%~dp0ponte\jarvis_ponte.py"
echo.
pause
