# Jarvis local

Asistente de voz que corre **entero en tu laptop**: nada de lo que dices sale a internet.
Internet solo se usa la primera vez, para bajar los modelos.

| Pieza | Herramienta |
|---|---|
| Activación («Hey Jarvis») | openWakeWord |
| Oído (voz → texto) | faster-whisper |
| Cerebro | Ollama (`qwen2.5:7b`) |
| Voz (texto → voz) | Piper (`es_MX-claude-high`) |
| Memoria | `memoria.json`, en tu laptop |

## Windows: lo más fácil

1. Instala **Python** (python.org, marca «Add python.exe to PATH») y **Ollama** (ollama.com).
2. Doble clic en **`instalar.bat`** (una sola vez; baja unos 5 GB).
3. Doble clic en **`jarvis.bat`** cada vez que quieras usarlo.

## Instalación manual (una sola vez)

1. **Python 3.10 o más nuevo:** python.org (en Windows marca «Add to PATH»).
2. **Ollama:** ollama.com → instalar. Luego, en la terminal:
   ```
   ollama pull qwen2.5:7b
   ```
3. **Las librerías** (dentro de esta carpeta):
   ```
   python -m venv .venv
   .venv\Scripts\activate          # Windows
   source .venv/bin/activate       # Mac / Linux
   pip install -r requirements.txt
   pip install --no-deps openwakeword
   ```
   En Linux, si falla el micrófono: `sudo apt install libportaudio2`.

## Uso, por fases

```
python jarvis.py --texto    # 1. chat escrito: prueba el cerebro
python jarvis.py --voz      # 2. Enter, hablas, te responde con voz
python jarvis.py            # 3. dices «Hey Jarvis» y te escucha
```

Prueba decirle: «¿Qué hora es?», «Abre Focus Flow», «Recuerda que mi examen es el 15», «Apágate».

## Ajustes (arriba de `jarvis.py`)

- `MODELO_IA`: si va lento, usa `llama3.2:3b`. Si tienes tarjeta gráfica, prueba uno más grande.
- `MODELO_OIDO`: `base` es más rápido y `medium` más preciso.
- `SENSIBILIDAD_ACTIVACION`: bájala si no te escucha y súbela si se activa solo.

## Agregar una habilidad nueva

1. Escribe la función de Python (por ejemplo `def poner_musica(cancion): ...`).
2. Agrégala a `HERRAMIENTAS`.
3. Descríbela en `DEFINICIONES`.

El modelo decide solo cuándo usarla.

## Poderes (versión 7, en `poderes.py`)

| Dile… | Hace |
|---|---|
| «Pon música de Los Abuelos de la Nada» | La pone en YouTube Music |
| «Pausa», «siguiente canción», «sube el volumen», «silencio» | Controla la laptop |
| «¿Qué tengo hoy?», «¿qué tengo mañana?» | Lee tu Google Calendar (opción 7 de `jarvis.bat`) |
| «Abre Focus Flow», «sesión de estudio» | Abre Focus Flow |
| «Abre Word / Excel / calculadora / BilleFlash» | Abre programas y tus apps |
| «¿Va a llover?», «¿qué clima hace en Lima?» | Clima (Open-Meteo) |
| «Recuérdame en 20 minutos sacar la ropa» | Te avisa con voz |
| «Apaga la laptop en 30 minutos», «cancela el apagado», «bloquea la pantalla» | Control de la PC |
| «Noticias de Cochabamba» | Titulares de Google Noticias |

Archivos privados que **no** se suben a GitHub: `clave_elevenlabs.txt`, `config.json` (voz elegida y la dirección secreta del calendario) y `memoria.json`.

## Cerebro en la nube: Claude (versión 11, `nube.py`)

Opción 10 de `jarvis.bat`. Necesita una clave de console.anthropic.com (prepago, se paga por uso).
Las órdenes conocidas (hora, música, volumen…) se siguen haciendo en la laptop, gratis; todo lo demás
lo piensa Claude, que también puede buscar en internet. Con Claude conectado, lo que le dices y tus
recuerdos viajan a Anthropic. Si no hay internet, Jarvis vuelve solo a Ollama. La clave queda en
`clave_claude.txt`, que no se sube a GitHub.

## Cerebro gratis: Groq (versión 12, `gratis.py`)

Opción 11 de `jarvis.bat`. Clave gratis de console.groq.com (sin tarjeta). Modelos abiertos grandes, con
límite de pedidos por minuto y por día; al pasarse, Jarvis vuelve a Ollama. Con Groq conectado, lo que le
dices y tus recuerdos viajan a Groq. Si hay clave de Claude, se usa Claude primero.

## Tus apps (versión 19, `apps.py`)

Al abrir Val Q, Bitácora, BilleFlash, Focus Flow o Mi Diario en Chrome de la laptop, cada app manda a Rojo
(`POST http://127.0.0.1:8765/apps`) **el mismo resumen que su widget de Rachas** (mismas reglas de privacidad).
Rojo solo acepta mensajes de `https://jcoronadoccorimanya08-jpg.github.io` y los guarda en `apps.json`
(local, no se sube). Las órdenes (`/preguntar`, `/hablar`, `/apagar`) solo se aceptan desde la propia pantalla
de Rojo: una página de internet no puede mandarle nada.

Preguntas: «¿cómo van mis apps?», «¿qué me falta en Val Q?», «¿cómo va Bitácora?», «¿cuánto gasté hoy?»,
«¿qué pagos tengo esta semana?», «¿cuánto estudié hoy?», «¿cómo va mi diario?».

## Versión 22: más estable, más rápido y se actualiza solo

- **Se actualiza solo** (`actualizar.py`): al prender, mira en GitHub si `VERSION` subió y baja los archivos de
  `ARCHIVOS` (todo o nada; nunca toca claves, `config.json`, `memoria.json`, `apps.json`, voces ni registros).
  Un `.bat` no se cambia mientras corre: queda como `.bat.nuevo` y se cambia solo la próxima vez que se abre.
- **No se cae**: si falla el micrófono, el parlante o internet, avisa y sigue. Con Groq no espera a Ollama.
- **Oído**: uno liviano en la laptop busca «Rojo» al comienzo de la frase; la frase la transcribe Groq
  (Whisper grande). Filtra el «ruido inventado» de Whisper. Opción 12: probar y calibrar el micrófono.
- **Voz por frases**: empieza a hablar mientras prepara el resto.
- **Pantalla**: versión, barra del micrófono, lo que oyó y qué apps le hablan.
- **Registro**: todo queda en `rojo.log` (solo en la laptop) para revisar qué pasó.

## Antes de publicar un cambio (para quien mantenga Rojo)

1. `python pruebas.py` (corre sin micrófono ni internet, en una copia temporal): todas deben pasar.
2. Sube el número de `VERSION` (si no, el actualizador no baja nada).
3. Si agregas o quitas un archivo, actualiza `ARCHIVOS` (la prueba lo revisa).
4. Nunca subas claves ni datos: `.gitignore` bloquea `clave_*.txt`, `config.json`, `memoria.json`, `apps.json`
   y los registros.

## WhatsApp y estudio (versiones 26 y 27)

- **WhatsApp** (`poderes.py`): «mándale a mi mamá que ya salí» deja el mensaje escrito en WhatsApp
  (de escritorio o Web); solo se envía si dices «envíalo» (Rojo aprieta Enter en la ventana de WhatsApp).
  Contactos: «guarda el número de mi mamá: 71234567» u opción 13. Se guardan solo en `config.json`.
- **Estudiar con tus PDFs** (`estudio.py`): lee PDF, .txt y .md de tus carpetas de estudio (opción 14;
  por defecto `Documentos\Rojo Estudio`). «Explícame … según mis apuntes», «resume el PDF de …»,
  «hazme 5 preguntas de …» (examen oral: te pregunta, te corrige y te da tu nota). A Groq solo van los
  pedacitos que tienen que ver con la pregunta. Lo leído queda en `estudio.json` (local).
- **Word y Excel** (`oficina.py`, versión 28): «escribe en Word: …», «hazme un documento sobre …» (o «… con mis
  apuntes»), «arma una tabla de …», «anota en Excel: …». Todo se guarda en `Documentos\Rojo`.

## Puente de Google (versión 29, `puente.gs` + `puente.py`)

Un programita que vive en **tu** cuenta de Google (script.google.com) y le da a Rojo tu agenda al instante,
tu Gmail (solo leer) y hojas de cálculo; también lo usa «Rojo de bolsillo» (el celular). Se conecta con la
opción 15 de `jarvis.bat`: Rojo copia el código, abre script.google.com y te guía (Implementar → Aplicación web →
Ejecutar como: Yo → Cualquier usuario). Google mostrará «Google no verificó esta app»: es normal, porque el
programa es tuyo y no está publicado; se acepta con Configuración avanzada → Ir a Puente de Rojo.

- Agenda: «¿qué tengo mañana?» (al instante), crear eventos sin darle Guardar, «borra el práctico de mi agenda»,
  «mueve la clase de anatomía al viernes a las 10». Para mover o borrar **siempre pregunta**; solo lo hace si
  dices «sí». En un evento que se repite (una clase de cada semana) cambia solo el de ese día.
- Gmail: «¿tengo correos nuevos?», «léeme el correo de la universidad», «resúmeme mis correos». Nunca manda ni
  borra correos.
- Seguridad: el puente solo responde a quien tenga la clave secreta que Rojo genera al azar (se guarda solo en
  `config.json`). Tu clave de Groq queda en las propiedades del script, en tu cuenta; nunca en el código.
- Pruebas del puente: `node pruebas_puente.js` (Google simulado).

## Modos, pantalla y archivos (versión 30: `modos.py`, `ojos.py`, `archivos.py`)

- **Modo estudio** («modo estudio», «vamos a estudiar», «… con música»): abre Focus Flow. Si pasas más de 2
  minutos seguidos en YouTube, Instagram, TikTok, Facebook, Netflix, Twitch, Reddit o X, Rojo te lo recuerda con
  cariño (como mucho cada 10 minutos). Solo mira el **título** de la ventana del frente; no guarda nada.
  «Es para estudiar» deja ese sitio en paz; «terminé de estudiar» lo apaga (se apaga solo a las 6 horas).
- **Modo examen** («modo examen», «modo examen de hematología»): busca tu próximo examen en la agenda, te dice
  cuánto falta, abre Focus Flow y te toma 5 preguntas de tus apuntes.
- **Buenas noches** («me voy a dormir», o «buenas noches» desde las 9 de la noche): lo que tienes mañana y el
  clima, cierra la música, apaga la pantalla y no te habla solo hasta las 6. «Buenos días»: hora, clima y lo de hoy.
- **¿Qué hay en mi pantalla?** («¿qué dice esto?», «mira mi pantalla y dime la respuesta»): foto de la pantalla
  principal, solo cuando lo pides; va a un modelo de Groq que ve imágenes y no se guarda.
- **Buscar archivos** («busca el PDF de anemias», «¿dónde está el Excel de notas?», «abre el pdf de hemato
  clase»): por el nombre, en Escritorio, Documentos, Descargas, Imágenes, Videos, Música, OneDrive y tus carpetas
  de estudio. Luego «abre el 2».

## Rojo de bolsillo: Rojo en tu celular (versión 31, `celular.py` + la carpeta `rojo-movil/` del sitio)

App web para el celular: <https://jcoronadoccorimanya08-jpg.github.io/rojo-movil/>. Se conecta **una vez** con un
código QR: en la laptop, «Rojo, conecta mi celular» o `jarvis.bat` → opción 16 (necesita el puente de Google,
opción 15). El código lleva la dirección del puente y su clave; la página que lo muestra se borra sola en 90 segundos.
Luego, en Chrome del celular: menú ⋮ → «Agregar a la pantalla principal».

- Hablas tocando el círculo (dictado de Chrome) o escribiendo. Responde en voz alta con la voz del celular.
- Rápido, sin IA: hora, fecha, agenda, correos, clima, WhatsApp («mándale a mi mamá que…»: deja el mensaje listo y
  tú le das enviar), música (YouTube Music), abrir tus apps, «recuérdame en 20 minutos…» (queda en Google Calendar
  con aviso: te suena el celular), buenas noches y buenos días.
- Con IA (Groq a través de tu puente; la clave de Groq nunca está en el celular): conversar, agendar, mover y borrar
  eventos (siempre pregunta antes), buscar en internet, armar hojas de Google, recordar cosas.
- Los contactos de WhatsApp son los mismos en la laptop y el celular (se juntan solos por el puente).
- En el celular solo se guarda (`rojo-movil.*`): la conexión con el puente, tu nombre, tu ciudad, tus ajustes y lo que
  le pidas recordar. Pruebas: `node jarvis/pruebas_movil.js` (desde la carpeta del sitio; celular simulado).

## Versión 32: diagnóstico, novedades, recordatorios en el celular y tu día en la pantalla

- **Diagnóstico** (`diagnostico.py`): «Rojo, diagnóstico» (u opción 17, o el botón de la pantalla) revisa internet,
  Groq, el puente (y su versión), la agenda, el micrófono, tus apps, tus apuntes, tus contactos y el arranque con
  Windows. «Copia el informe» deja un informe sin claves en el portapapeles y en `Documentos\Rojo`.
- **Novedades**: después de actualizarse, Rojo lo cuenta una vez en el saludo; «¿qué hay de nuevo?» las repite.
- **Recordatorios**: «recuérdame a las 8 de la noche…», «mañana a las 7…», «el viernes a las 3 de la tarde…»,
  «al mediodía…». Con el puente, además quedan en Google Calendar con aviso: te suena el celular.
- **Horas dichas con palabras**: «a las ocho y media», «a las ocho menos cuarto», «a las doce de la noche».
- **Correos importantes**: «¿tengo correos importantes?».
- **Puente más firme**: si Google falla un momento, Rojo reintenta lo que solo lee (nunca un borrado).
- **Pantalla**: muestra tu agenda de hoy y tiene botones de diagnóstico, informe y novedades.

## Versión 34: revisión completa

- **«¿Cómo me fue esta semana?»** (`apps.py`): los últimos 7 días de cada app (solo números: días ganados, limpios,
  con tu meta, cerrados o escritos), dónde te fue mejor, tu próximo examen y cuántos eventos vienen.
- **Recordatorios del celular en la laptop**: los «⏰» que pones en el celular también suenan en la laptop a su hora
  (y los de la laptop siguen sonando aunque Rojo se haya reiniciado).
- **Correcciones**: «hazme un informe sobre…» vuelve a ser un documento de Word; «recuérdame…» gana a los modos, al
  correo y a la agenda; un «¿qué?», «eso» o «va» sueltos ya no confirman un borrado; «las ocho y cuarto» ya no se
  toma como «el cuarto» de una lista; «mueve … a las ocho» con la hora en palabras; volver a conectar el mismo puente
  no desconecta el celular ni borra sus contactos; cambiar la clave de Groq también la cambia en el puente;
  «buenas noches» pasada la medianoche cuenta lo del día que empieza; config.json se guarda entero aunque escriban
  varios a la vez; el código QR se borra al apretar Enter; el saludo cuenta lo nuevo con frases completas.

## Versión 37 (puente 3, celular 1.3): órdenes del celular a la laptop y la voz de ElevenLabs en el celular

- **Órdenes**: en el celular, «en la laptop, pon música», «dile a la laptop que abra Word», «abre Word en la laptop»,
  «¿está prendida mi laptop?». La orden queda unos minutos en la memoria rápida del puente (CacheService); Rojo en
  la laptop la revisa cada 10 segundos, la cumple como si se la dijeras y la respuesta vuelve al celular.
- **Voz**: el puente le presta al celular tu voz de ElevenLabs (la clave queda en el puente, nunca en el celular). En
  Ajustes del celular se elige Chris, Will, Liam o George. Gasta tus créditos de ElevenLabs.
- Hay que actualizar el puente una vez: opción 15 (copia el código nuevo y guía la «Nueva versión»).
