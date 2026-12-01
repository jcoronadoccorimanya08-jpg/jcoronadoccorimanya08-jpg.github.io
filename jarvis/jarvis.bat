@echo off
if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )
chcp 65001 >nul
cd /d "%~dp0"
rem Quita la marca de "descargado de internet" para que Windows no pregunte "Ejecutar" al prender
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%~dp0' -File -ErrorAction SilentlyContinue | Unblock-File -ErrorAction SilentlyContinue" >nul 2>nul
rem Que Windows no baje la musica cuando Rojo usa el microfono (Sonido > Comunicaciones > No hacer nada)
reg add "HKCU\Software\Microsoft\Multimedia\Audio" /v UserDuckingPreference /t REG_DWORD /d 3 /f >nul 2>nul
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\Ollama;%LOCALAPPDATA%\Programs\Python\Launcher"
if not exist .venv (
  echo Primero abre instalar.bat
  pause & exit /b 1
)
call .venv\Scripts\activate.bat
python actualizar.py
rem Si la actualizacion trajo un menu nuevo, se cambia ahora mismo (no la proxima vez)
if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )
echo Revisando que todo este al dia...
pip install -q -r requirements.txt >nul 2>nul
pip install -q --no-deps openwakeword >nul 2>nul
echo.
echo  1. Escribirle (probar el cerebro)
echo  2. Hablarle con Enter
echo  3. Hablarle diciendo "Rojo" (sin pantalla)
echo  4. Rojo con pantalla (recomendado)
echo  5. Poner o quitar la clave de ElevenLabs
echo  6. Elegir la voz de Rojo
echo  7. Conectar Google Calendar por direccion iCal (mejor: la 15)
echo  8. Crear el icono de Rojo en el escritorio
echo  9. Tu nombre, tu ciudad y encender Rojo con la laptop
echo 10. Conectar Claude (cerebro de pago, el mas inteligente)
echo 11. Conectar Groq (cerebro inteligente GRATIS)
echo 12. Probar y calibrar el microfono
echo 13. Contactos de WhatsApp
echo 14. Carpetas de estudio (tus PDFs)
echo 15. Puente de Google (agenda al instante, Gmail y tu celular)
echo 16. Rojo en tu celular (codigo QR)
echo 17. Diagnostico (revisar que todo este bien y copiar el informe)
echo.
set /p op=Elige un numero: 
if "%op%"=="1" python jarvis.py --texto
if "%op%"=="2" python jarvis.py --voz
if "%op%"=="3" python jarvis.py
if "%op%"=="4" python jarvis.py --pantalla
if "%op%"=="5" python jarvis.py --clave
if "%op%"=="6" python jarvis.py --voces
if "%op%"=="7" python jarvis.py --calendario
if "%op%"=="8" call crear_icono.bat
if "%op%"=="9" python jarvis.py --inicio
if "%op%"=="10" python jarvis.py --claude
if "%op%"=="11" python jarvis.py --groq
if "%op%"=="12" python jarvis.py --microfono
if "%op%"=="13" python jarvis.py --contactos
if "%op%"=="14" python jarvis.py --estudio
if "%op%"=="15" python jarvis.py --puente
if "%op%"=="16" python jarvis.py --celular
if "%op%"=="17" python jarvis.py --diagnostico
pause
