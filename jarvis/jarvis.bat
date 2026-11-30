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
echo  4. Modo Jarvis con pantalla (recomendado)
echo  5. Poner o quitar la voz humana (ElevenLabs)
echo.
set /p op=Elige 1, 2, 3, 4 o 5: 
if "%op%"=="1" python jarvis.py --texto
if "%op%"=="2" python jarvis.py --voz
if "%op%"=="3" python jarvis.py
if "%op%"=="4" python jarvis.py --pantalla
if "%op%"=="5" python jarvis.py --clave
pause
