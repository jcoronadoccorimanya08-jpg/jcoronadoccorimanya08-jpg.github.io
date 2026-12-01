@echo off
if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue" >nul 2>nul
rem Que Windows no baje la musica cuando Rojo usa el microfono (Sonido > Comunicaciones > No hacer nada)
reg add "HKCU\Software\Microsoft\Multimedia\Audio" /v UserDuckingPreference /t REG_DWORD /d 3 /f >nul 2>nul
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama;%LOCALAPPDATA%\Programs\Python\Launcher"
title Rojo (no cierres esta ventana: minimizala)
if not exist .venv (
  echo Primero abre instalar.bat
  pause & exit /b 1
)
call .venv\Scripts\activate.bat
python actualizar.py
rem Si la actualizacion trajo un menu nuevo, se cambia ahora mismo (no la proxima vez)
if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )
python jarvis.py --pantalla
if errorlevel 1 pause
