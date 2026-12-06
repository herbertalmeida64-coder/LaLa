@echo off
rem Abre o instalador do LaLa. Nao pede administrador.
rem A politica de execucao vale so para esta janela; nada muda no Windows.
rem Os argumentos passam direto para o Instalar.ps1: -SoVerificar, -Idioma pt, -Idioma en.
rem Sem -Idioma, as mensagens seguem o idioma do Windows.
title Instalar o LaLa / Install LaLa
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Instalar.ps1" %*
echo.
pause
