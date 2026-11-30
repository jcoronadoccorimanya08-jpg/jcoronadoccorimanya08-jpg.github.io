"""
Poderes de Jarvis: órdenes que se cumplen al toque, sin pasar por la IA
(la IA local pequeña a veces no usa bien sus herramientas, así que estas
órdenes se reconocen por palabras y se ejecutan directo).

Cada poder devuelve el texto que Jarvis dice, o None si la frase no era para él.
"""

import datetime
import json
import os
import re
import subprocess
import threading
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

CARPETA = Path(__file__).parent
ARCHIVO_CONFIG = CARPETA / "config.json"      # privado: no se sube a GitHub
EN_WINDOWS = os.name == "nt"
SITIO = "https://jcoronadoccorimanya08-jpg.github.io"
NAVEGADOR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

# Se llama cuando un recordatorio vence (jarvis.py la conecta con la voz).
AVISAR = print


# ----------------------------------------------------------------- ajustes
def config():
    try:
        return json.loads(ARCHIVO_CONFIG.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def guardar_config(**cambios):
    datos = config()
    datos.update(cambios)
    ARCHIVO_CONFIG.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def ciudad():
    return config().get("ciudad", "Cochabamba")


# ----------------------------------------------------------------- utilidades
def limpiar(texto: str) -> str:
    """minúsculas, sin tildes ni signos: '¿Qué tal?' -> 'que tal'."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s:]", " ", t).strip()


def leer_url(url, timeout=10):
    with urllib.request.urlopen(urllib.request.Request(url, headers=NAVEGADOR), timeout=timeout) as r:
        return r.read()


NUMEROS = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
           "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "quince": 15, "veinte": 20,
           "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "sesenta": 60}


def a_numero(palabra: str):
    palabra = palabra.strip()
    if palabra.isdigit():
        return int(palabra)
    return NUMEROS.get(palabra)


def minutos_en(t: str):
    """'en 20 minutos' -> 20, 'en media hora' -> 30, 'en 2 horas' -> 120."""
    if "media hora" in t:
        return 30
    m = re.search(r"(\d+|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte|"
                  r"treinta|cuarenta|sesenta)\s+(minuto|minutos|min|hora|horas|segundo|segundos)", t)
    if not m:
        return None
    n = a_numero(m.group(1))
    unidad = m.group(2)
    if unidad.startswith("hora"):
        return n * 60
    if unidad.startswith("segundo"):
        return n / 60
    return n


def ruta_chrome():
    if not EN_WINDOWS:
        return None
    for r in (r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
              r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
              r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"):
        r = os.path.expandvars(r)
        if os.path.exists(r):
            return r
    return None


def abrir_url(url):
    """Abre en Chrome si está instalado; si no, en el navegador de siempre."""
    chrome = ruta_chrome()
    if chrome:
        subprocess.Popen([chrome, url])
    else:
        webbrowser.open(url)


# ----------------------------------------------------------- teclas de Windows
TECLAS = {"subir": 0xAF, "bajar": 0xAE, "silencio": 0xAD,
          "pausa": 0xB3, "siguiente": 0xB0, "anterior": 0xB1}


def tecla(nombre, veces=1):
    if not EN_WINDOWS:
        return False
    import ctypes
    codigo = TECLAS[nombre]
    for _ in range(veces):
        ctypes.windll.user32.keybd_event(codigo, 0, 0, 0)
        ctypes.windll.user32.keybd_event(codigo, 0, 2, 0)
    return True


# ----------------------------------------------------------------- música
def primer_video(busqueda: str):
    """Busca en YouTube y devuelve el id del primer video, o None."""
    html = leer_url("https://www.youtube.com/results?search_query=" + urllib.parse.quote(busqueda))
    m = re.search(rb'"videoId":"([\w-]{11})"', html)
    return m.group(1).decode() if m else None


def poner_musica(que: str):
    que = que.strip() or "música para estudiar"
    try:
        video = primer_video(que)
    except Exception:
        video = None
    if video:
        abrir_url(f"https://music.youtube.com/watch?v={video}")
    else:
        abrir_url("https://music.youtube.com/search?q=" + urllib.parse.quote(que))
    return f"Poniendo {que}."


# ----------------------------------------------------------------- calendario
def eventos_del_dia(dia: datetime.date):
    url = config().get("calendario")
    if not url:
        return None
    import icalendar
    import recurring_ical_events
    cal = icalendar.Calendar.from_ical(leer_url(url, timeout=15))
    zona = datetime.datetime.now().astimezone().tzinfo
    inicio = datetime.datetime.combine(dia, datetime.time.min, zona)
    fin = inicio + datetime.timedelta(days=1)
    eventos = []
    for ev in recurring_ical_events.of(cal).between(inicio, fin):
        cuando = ev.get("DTSTART").dt
        nombre = str(ev.get("SUMMARY", "Sin título"))
        if isinstance(cuando, datetime.datetime):
            cuando = cuando.astimezone(zona)
            eventos.append((cuando.strftime("%H:%M"), nombre))
        else:
            eventos.append(("todo el día", nombre))
    return sorted(eventos)


def leer_agenda(t: str):
    dia = datetime.date.today()
    cual = "hoy"
    if "pasado manana" in t:
        dia, cual = dia + datetime.timedelta(days=2), "pasado mañana"
    elif "manana" in t:
        dia, cual = dia + datetime.timedelta(days=1), "mañana"
    try:
        eventos = eventos_del_dia(dia)
    except Exception:
        return "No pude leer tu calendario. Revisa tu internet."
    if eventos is None:
        return "Todavía no conectas tu Google Calendar. Ábrelo desde jarvis punto bat, opción 7."
    if not eventos:
        return f"No tienes nada en tu calendario para {cual}. Día libre."
    partes = [f"a las {hora_hablada(h)}, {n}" if h != "todo el día" else f"todo el día, {n}" for h, n in eventos]
    return f"Para {cual} tienes {len(eventos)}: " + "; ".join(partes) + "."


# ----------------------------------------------------------------- clima
CLIMA = {0: "despejado", 1: "casi despejado", 2: "parcialmente nublado", 3: "nublado",
         45: "con neblina", 48: "con neblina", 51: "con llovizna", 53: "con llovizna",
         55: "con llovizna fuerte", 61: "con lluvia ligera", 63: "con lluvia", 65: "con lluvia fuerte",
         71: "con nieve", 80: "con chubascos", 81: "con chubascos", 82: "con chubascos fuertes",
         95: "con tormenta", 96: "con tormenta y granizo", 99: "con tormenta y granizo"}


def hora_hablada(hhmm: str) -> str:
    """'18:45' -> '6:45 de la tarde'; '07:00' -> '7 de la mañana'."""
    h, m = (int(x) for x in hhmm.split(":"))
    parte = "de la mañana" if h < 12 else "de la tarde" if h < 19 else "de la noche"
    h12 = h % 12 or 12
    return f"{h12}{':' + f'{m:02d}' if m else ''} {parte}"


def clima(lugar: str):
    geo = json.loads(leer_url("https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name="
                              + urllib.parse.quote(lugar)))
    if not geo.get("results"):
        return f"No encontré la ciudad {lugar}."
    g = geo["results"][0]
    datos = json.loads(leer_url(
        "https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=2"
        f"&latitude={g['latitude']}&longitude={g['longitude']}"
        "&current=temperature_2m,apparent_temperature,precipitation,weather_code,cloud_cover"
        "&hourly=precipitation_probability,precipitation"
        "&daily=temperature_2m_max,temperature_2m_min"))
    ahora, dia, horas = datos["current"], datos["daily"], datos["hourly"]
    temp = round(ahora["temperature_2m"])

    # Lo que pasa AHORA: solo decimos lluvia si de verdad está cayendo.
    if ahora.get("precipitation", 0) >= 0.2:
        cielo = CLIMA.get(ahora["weather_code"], "con lluvia")
        if "lluvi" not in cielo and "llovizna" not in cielo and "chubasco" not in cielo and "tormenta" not in cielo:
            cielo = "con lluvia"
    else:
        nubes = ahora.get("cloud_cover", 50)
        cielo = ("despejado" if nubes < 20 else "parcialmente nublado" if nubes < 60 else "nublado") + ", sin lluvia"

    # Las próximas 12 horas: ¿a qué hora podría llover?
    hora_actual = ahora["time"][:13]
    proximas = [(t, p) for t, p in zip(horas["time"], horas["precipitation_probability"]) if t[:13] > hora_actual][:12]
    lluviosa = next(((t, p) for t, p in proximas if (p or 0) >= 50), None)
    if lluviosa:
        pronostico = f"Podría llover desde las {hora_hablada(lluviosa[0][11:16])}, con {lluviosa[1]} por ciento de probabilidad."
    else:
        maxima = max((p or 0 for _, p in proximas), default=0)
        pronostico = ("No se espera lluvia en las próximas horas." if maxima < 30
                      else f"Hay poca probabilidad de lluvia, como máximo {maxima} por ciento.")
    sensacion = round(ahora.get("apparent_temperature", temp))
    extra = f", con sensación de {sensacion}" if abs(sensacion - temp) >= 3 else ""
    return (f"En {g['name']} hay {temp} grados{extra}, {cielo}. "
            f"Hoy entre {round(dia['temperature_2m_min'][0])} y {round(dia['temperature_2m_max'][0])} grados. "
            f"{pronostico}")


# ----------------------------------------------------------------- recordatorios
def recordar_en(minutos: float, que: str):
    que = que.strip() or "lo que me pediste"
    def sonar():
        AVISAR(f"Te recuerdo: {que}.")
    threading.Timer(minutos * 60, sonar).start()
    cuando = f"{round(minutos)} minuto{'s' if round(minutos) != 1 else ''}" if minutos >= 1 else "unos segundos"
    return f"Listo. En {cuando} te recuerdo {que}."


# ----------------------------------------------------------------- programas
PROGRAMAS = {
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "bloc de notas": "notepad",
    "calculadora": "calc", "explorador": "explorer", "archivos": "explorer", "paint": "mspaint",
    "chrome": "chrome", "edge": "msedge", "configuracion": "ms-settings:", "spotify": "spotify:",
    "whatsapp": "whatsapp:", "camara": "microsoft.windows.camera:",
}
WEBS = {
    "rachas": f"{SITIO}/", "val q": f"{SITIO}/val-quirurgico/", "bitacora": f"{SITIO}/Bitacora/",
    "billeflash": f"{SITIO}/BilleFlash/", "diario": f"{SITIO}/diario/", "focus flow": f"{SITIO}/focus-flow/",
    "youtube music": "https://music.youtube.com", "youtube": "https://www.youtube.com",
    "calendario": "https://calendar.google.com", "gmail": "https://mail.google.com",
    "correo": "https://mail.google.com", "classroom": "https://classroom.google.com",
}


def abrir(que: str):
    que = que.strip()
    for nombre, url in WEBS.items():
        if nombre in que:
            abrir_url(url)
            return f"Abriendo {nombre}."
    for nombre, programa in PROGRAMAS.items():
        if nombre in que:
            if not EN_WINDOWS:
                return "Eso solo funciona en Windows."
            try:
                os.startfile(programa)
                return f"Abriendo {nombre}."
            except OSError:
                return f"No encontré {nombre} en tu laptop."
    return None


# ----------------------------------------------------------------- el reconocedor
def ejecutar(texto: str):
    """Si la frase es una orden conocida, la cumple y devuelve lo que Jarvis dice."""
    t = limpiar(texto)

    # Recordatorios: "recuérdame en 20 minutos sacar la ropa"
    if "recuerdame" in t or "avisame" in t:
        minutos = minutos_en(t)
        if minutos:
            que = re.sub(r".*?(recuerdame|avisame)\s*", "", t)
            que = re.sub(r"(dentro de |en )?(\d+|un|una|media|dos|tres|cuatro|cinco|seis|siete|ocho|"
                         r"nueve|diez|quince|veinte|treinta|cuarenta|sesenta)\s+(minutos?|min|horas?|"
                         r"segundos?)\s*", "", que)
            que = re.sub(r"^(que|de|para)\s+", "", que)
            return recordar_en(minutos, que)

    # Volumen
    if "volumen" in t or "silencio" in t or "silencia" in t or "mutea" in t:
        if not EN_WINDOWS:
            return "Eso solo funciona en Windows."
        if "silencio" in t or "silencia" in t or "mutea" in t or "quita el sonido" in t:
            tecla("silencio")
            return "Listo."
        if any(p in t for p in ("sube", "subele", "mas alto", "aumenta")):
            tecla("subir", 10 if "mucho" in t or "todo" in t else 5)
            return "Volumen arriba."
        if any(p in t for p in ("baja", "bajale", "mas bajo", "disminuye")):
            tecla("bajar", 10 if "mucho" in t else 5)
            return "Volumen abajo."

    # Controles de la música
    if re.search(r"\b(siguiente|pasa)\b.*\b(cancion|tema)\b|\bsiguiente cancion\b|^siguiente$", t):
        return "Siguiente." if tecla("siguiente") else "Eso solo funciona en Windows."
    if re.search(r"\b(anterior)\b", t) and ("cancion" in t or "tema" in t or t == "anterior"):
        return "Anterior." if tecla("anterior") else "Eso solo funciona en Windows."
    if re.search(r"\b(pausa|pausala|deten|para la musica|quita la musica|continua|reanuda)\b", t):
        return "Listo." if tecla("pausa") else "Eso solo funciona en Windows."

    # Apagar o bloquear la laptop
    if re.search(r"\bcancela(r)?\b.*\bapagado\b|\bno apagues\b", t):
        if EN_WINDOWS:
            subprocess.run(["shutdown", "/a"], capture_output=True)
        return "Cancelé el apagado."
    if re.search(r"\b(apaga|apagar|reinicia|reiniciar)\b.*\b(laptop|computadora|pc|compu|maquina)\b", t):
        minutos = minutos_en(t) or 1
        reiniciar = "reinici" in t
        if EN_WINDOWS:
            subprocess.run(["shutdown", "/r" if reiniciar else "/s", "/t", str(int(minutos * 60))],
                           capture_output=True)
        accion = "Reinicio" if reiniciar else "Apago"
        return (f"{accion} la laptop en {round(minutos)} minuto{'s' if minutos != 1 else ''}. "
                f"Si cambias de opinión, dime cancela el apagado.")
    if re.search(r"\bbloquea\b", t):
        if EN_WINDOWS:
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"])
        return "Bloqueando."

    # Focus Flow
    if "focus" in t or "pomodoro" in t or re.search(r"\b(sesion de estudio|a estudiar|empezar a estudiar|"
                                                    r"empieza a estudiar|modo estudio)\b", t):
        abrir_url(f"{SITIO}/focus-flow/")
        return "Abriendo Focus Flow. A darle con todo."

    # Calendario
    if re.search(r"\b(agenda|calendario|eventos|pendientes)\b|que tengo (hoy|manana|pasado)|"
                 r"tengo algo (hoy|manana)|mis clases", t) and "abre" not in t:
        return leer_agenda(t)

    # Clima
    if re.search(r"\b(clima|temperatura|llover|llueve|lluvia|calor|frio)\b|que tiempo hace|como esta el tiempo", t):
        m = re.search(r"\ben\s+([a-z ]+)$", t)
        lugar = m.group(1).strip() if m and m.group(1).strip() not in ("la calle", "casa") else ciudad()
        try:
            return clima(lugar)
        except Exception:
            return "No pude ver el clima. Revisa tu internet."

    # Música: "pon música de Los Abuelos de la Nada", "reproduce Mil horas"
    m = re.search(r"\b(pon|ponme|reproduce|reproducir|toca|quiero escuchar|escuchar)\b\s+(.*)", t)
    if m and not re.search(r"\b(recordatorio|alarma|volumen)\b", t):
        que = re.sub(r"^(la |el |un |una |algo de |musica de |musica |la cancion |cancion |canciones de )+",
                     "", m.group(2))
        que = re.sub(r"\s+en (youtube( music)?|spotify)$", "", que)
        return poner_musica(que or "música")

    # Abrir apps y programas: "abre Word", "abre BilleFlash"
    m = re.search(r"\b(abre|abreme|abrir|inicia|lanza)\b\s+(.*)", t)
    if m:
        return abrir(m.group(2)) or None

    return None


# ----------------------------------------------------------------- internet
def pide_busqueda(texto: str):
    """'Busca en internet quién ganó el partido' -> 'quién ganó el partido'. None si no pide buscar."""
    t = limpiar(texto)
    m = re.search(r"\b(busca|buscame|investiga|googlea|averigua)\b(\s+en\s+(internet|google|la web))?\s+(.*)", t)
    if m and m.group(4).strip():
        return m.group(4).strip()
    m = re.search(r"\ben internet\b\s*(.*)", t)
    if m and m.group(1).strip():
        return m.group(1).strip()
    return None


def buscar_groq(consulta: str):
    """Groq Compound busca en internet por su cuenta y responde con datos actuales (gratis con tu clave)."""
    import gratis
    if not gratis.leer_clave():
        return None
    for modelo in ("groq/compound-mini", "groq/compound"):
        try:
            r = gratis.pedir("/chat/completions", {"model": modelo, "max_tokens": 700, "messages": [
                {"role": "user", "content": f"Busca en internet y responde en español, con datos concretos, "
                                            f"cifras y la fecha de la información: {consulta}"}]})
            texto = (r["choices"][0]["message"].get("content") or "").strip()
            if texto:
                return texto
        except Exception:
            continue
    return None


def buscar_ddg(consulta: str, cuantos=5):
    import html as html_lib
    datos = leer_url("https://html.duckduckgo.com/html/?kl=xl-es&q=" + urllib.parse.quote(consulta)).decode("utf-8", "ignore")
    titulos = re.findall(r'class="result__a"[^>]*>(.*?)</a>', datos, re.S)
    resumenes = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', datos, re.S)
    quitar = lambda x: html_lib.unescape(re.sub(r"<[^>]+>", "", x)).strip()
    return [f"{quitar(t)}: {quitar(r)}" for t, r in zip(titulos, resumenes)][:cuantos]


def buscar_wikipedia(consulta: str, cuantos=3):
    import html as html_lib
    datos = json.loads(leer_url("https://es.wikipedia.org/w/api.php?action=query&list=search&format=json"
                                f"&srlimit={cuantos}&srsearch=" + urllib.parse.quote(consulta)))
    return [f"{r['title']}: {html_lib.unescape(re.sub(r'<[^>]+>', '', r['snippet']))}"
            for r in datos.get("query", {}).get("search", [])]


def buscar_web(consulta: str, cuantos=5):
    """Primero Groq Compound (busca de verdad); si no, DuckDuckGo; si no, Wikipedia."""
    respuesta = buscar_groq(consulta)
    if respuesta:
        return [respuesta]
    for buscador in (buscar_ddg, buscar_wikipedia):
        try:
            resultados = buscador(consulta)
            if resultados:
                return resultados[:cuantos]
        except Exception:
            continue
    return []


# ----------------------------------------------------------------- saludo del día
def nombre():
    return config().get("nombre", "")


def saludo():
    """'Buenos días, señor Coronado. Son las 7:40...' con clima y agenda si se puede."""
    ahora = datetime.datetime.now()
    momento = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"
    quien = f", {nombre()}" if nombre() else ""
    partes = [f"{momento}{quien}. Son las {hora_hablada(f'{ahora:%H:%M}')}."]
    try:
        partes.append(clima(ciudad()))
    except Exception:
        pass
    try:
        eventos = eventos_del_dia(ahora.date())
        if eventos is not None:
            futuros = [(h, n) for h, n in eventos if h == "todo el día" or h >= f"{ahora:%H:%M}"]
            if futuros:
                lista = "; ".join(f"a las {hora_hablada(h)}, {n}" if h != "todo el día" else n for h, n in futuros[:3])
                partes.append(f"En tu agenda tienes: {lista}.")
            else:
                partes.append("No tienes nada más en la agenda por hoy.")
    except Exception:
        pass
    if ahora.hour < 12:
        partes.append("¿Cómo amaneciste? ¿Qué vamos a hacer hoy?")
    elif ahora.hour < 19:
        partes.append("¿Qué tal va el día? ¿En qué te ayudo?")
    else:
        partes.append("¿Cómo estuvo el día? ¿En qué te ayudo?")
    return " ".join(partes)


# ----------------------------------------------------------------- encender con Windows
def acceso_inicio(activar: bool):
    """Crea o borra el acceso directo de Jarvis en la carpeta Inicio de Windows."""
    if not EN_WINDOWS:
        return False
    destino = "[Environment]::GetFolderPath('Startup')+'\\Jarvis.lnk'"
    if activar:
        orden = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({destino}); "
                 f"$s.TargetPath='{CARPETA / 'iniciar_jarvis.bat'}'; $s.WorkingDirectory='{CARPETA}'; "
                 f"$s.IconLocation='{CARPETA / 'jarvis.ico'}'; $s.WindowStyle=7; $s.Save()")
    else:
        orden = f"Remove-Item ({destino}) -ErrorAction SilentlyContinue"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", orden],
                       capture_output=True)
    return r.returncode == 0
