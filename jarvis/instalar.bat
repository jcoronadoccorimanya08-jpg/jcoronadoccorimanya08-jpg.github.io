@echo off
if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )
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

set "PY="
for %%v in (3.13 3.12 3.11) do if not defined PY py -%%v -c "1" >nul 2>nul && set "PY=%%v"
if not defined PY (
  echo Necesito Python 3.12. La version 3.15 es muy nueva y las librerias de voz aun no funcionan en ella.
  echo Instala Python 3.12 desde python.org marcando "Add python.exe to PATH" y vuelve a abrir este archivo.
  pause & exit /b 1
)
echo Usando Python %PY%
if not exist .venv py -%PY% -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || (echo Fallo la instalacion de librerias. & pause & exit /b 1)
pip install --no-deps openwakeword

echo Descargando el cerebro (unos 4.7 GB, solo la primera vez)...
ollama pull qwen2.5:7b

echo.
echo === Listo. Abre jarvis.bat ===
pause
