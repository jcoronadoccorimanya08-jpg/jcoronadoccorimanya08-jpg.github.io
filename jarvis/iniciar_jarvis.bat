@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama;%LOCALAPPDATA%\Programs\Python\Launcher"
title Jarvis (no cierres esta ventana: minimizala)
if not exist .venv (
  echo Primero abre instalar.bat
  pause & exit /b 1
)
call .venv\Scripts\activate.bat
python jarvis.py --pantalla
if errorlevel 1 pause
