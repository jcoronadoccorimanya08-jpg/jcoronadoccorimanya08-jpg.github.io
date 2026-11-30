@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama;%LOCALAPPDATA%\Programs\Python\Launcher"
echo === Instalando Jarvis ===

where ollama >nul 2>nul
if errorlevel 1 (
  echo Falta Ollama. Instalalo desde https://ollama.com y vuelve a abrir este archivo.
  pause & exit /b 1
)

where py >nul 2>nul
if errorlevel 1 (
  echo Falta Python. Instalalo desde https://www.python.org marcando "Add python.exe to PATH".
  pause & exit /b 1
)

if not exist .venv py -3 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo Fallo la instalacion de librerias. & pause & exit /b 1)
pip install --no-deps openwakeword

echo Descargando el cerebro (unos 4.7 GB, solo la primera vez)...
ollama pull qwen2.5:7b

echo.
echo === Listo. Abre jarvis.bat ===
pause
