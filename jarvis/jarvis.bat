@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama;%LOCALAPPDATA%\Programs\Python\Launcher"
if not exist .venv (
  echo Primero abre instalar.bat
  pause & exit /b 1
)
call .venv\Scripts\activate.bat
echo.
echo  1. Escribirle (probar el cerebro)
echo  2. Hablarle con Enter
echo  3. Modo Jarvis: di "Hey Jarvis"
echo.
set /p op=Elige 1, 2 o 3: 
if "%op%"=="1" python jarvis.py --texto
if "%op%"=="2" python jarvis.py --voz
if "%op%"=="3" python jarvis.py
pause
