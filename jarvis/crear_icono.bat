@echo off
if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue" >nul 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Jarvis.lnk'); $s.TargetPath=$env:ComSpec; $s.Arguments='/c ""%~dp0iniciar_jarvis.bat""'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0jarvis.ico'; $s.WindowStyle=7; $s.Description='Jarvis'; $s.Save()"
if errorlevel 1 (
  echo No pude crear el icono.
) else (
  echo Listo: ya tienes el icono de Jarvis en tu escritorio.
)
pause
