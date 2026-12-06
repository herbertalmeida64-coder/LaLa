@echo off
rem Abre o instalador do LaLa. Nao pede administrador.
rem A politica de execucao vale so para esta janela; nada muda no Windows.
title Instalar o LaLa
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Instalar.ps1" %*
echo.
pause
