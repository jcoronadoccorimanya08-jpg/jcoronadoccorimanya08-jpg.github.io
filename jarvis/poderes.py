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
AL_LEER_AGENDA = lambda eventos: None             # jarvis.py la usa para mostrar tu día en la pantalla
RECORDATORIOS_PROPIOS = set()                       # los que esta laptop ya avisa con su reloj: (título, minuto)


# ----------------------------------------------------------------- ajustes
def config():
    try:
        return json.loads(ARCHIVO_CONFIG.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


_CANDADO_CONFIG = threading.Lock()


def guardar_config(**cambios):
    """Guarda sin pisar lo que otro hilo guardó al mismo tiempo y sin dejar el archivo a medias si se corta la luz."""
    with _CANDADO_CONFIG:
        datos = config()
        datos.update(cambios)
        temporal = ARCHIVO_CONFIG.with_name(ARCHIVO_CONFIG.name + ".nuevo")
        temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, ARCHIVO_CONFIG)


def documentos() -> Path:
    """La carpeta Documentos de verdad (en Windows puede estar dentro de OneDrive)."""
    if EN_WINDOWS:
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]
            # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
            guid = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            ruta = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(ruta)) == 0:
                valor = ruta.value
                ctypes.windll.ole32.CoTaskMemFree(ruta)
                if valor:
                    return Path(valor)
        except Exception:
            pass
    return Path.home() / "Documents"


def ciudad():
    return config().get("ciudad", "Cochabamba")


# ----------------------------------------------------------------- utilidades
def limpiar(texto: str) -> str:
    """minúsculas, sin tildes ni signos: '¿Qué tal?' -> 'que tal'."""
    t = unicodedata.normalize("NFD", texto.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w\s:]", " ", t).strip()


def alinear(texto: str) -> str:
    """Como limpiar(), pero sin cambiar el largo: sirve para recortar lo dicho tal cual (con tildes)."""
    salida = []
    for c in texto:
        base = unicodedata.normalize("NFD", c.lower())
        base = "".join(x for x in base if unicodedata.category(x) != "Mn")[:1] or " "
        salida.append(base if (base.isalnum() or base.isspace() or base in ":_") else " ")
    return "".join(salida)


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


ULTIMO = {"titulo": None}      # lo último que Rojo abrió, para "ciérralo"


def abrir_url(url, ventana_nueva=False, titulo=None):
    """Abre en Chrome si está instalado; si no, en el navegador de siempre.
    ventana_nueva: en su propia ventana, para poder cerrarla luego sin tocar tus otras pestañas."""
    chrome = ruta_chrome()
    if chrome:
        subprocess.Popen([chrome, "--new-window", url] if ventana_nueva else [chrome, url])
    else:
        webbrowser.open(url)
    if titulo:
        ULTIMO["titulo"] = titulo


PERFIL_ROJO = CARPETA / "perfil_chrome"      # Chrome aparte, solo para lo que Rojo abre y cierra (música)


def abrir_aparte(url, titulo):
    """Abre en un Chrome aparte (su propio perfil). Así Rojo lo puede cerrar entero, sin preguntas
    del tipo «¿Seguro que quieres salir?», y sin tocar tus pestañas de siempre."""
    chrome = ruta_chrome()
    if not chrome:
        return abrir_url(url, ventana_nueva=True, titulo=titulo)
    subprocess.Popen([chrome, f"--user-data-dir={PERFIL_ROJO}", "--no-first-run", "--no-default-browser-check",
                      "--autoplay-policy=no-user-gesture-required", "--new-window", url])
    ULTIMO["titulo"] = titulo
    ULTIMO["aparte"] = True


def cerrar_aparte():
    """Cierra al 100% el Chrome aparte de Rojo (y nada más)."""
    if not EN_WINDOWS:
        return False
    orden = ("$p = @(Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
             f"Where-Object {{ $_.CommandLine -like '*{PERFIL_ROJO.name}*' }}); "
             "$p | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; $p.Count")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", orden],
                       capture_output=True, text=True)
    ULTIMO["aparte"] = False
    try:
        return int((r.stdout or "0").strip().splitlines()[-1]) > 0     # ¿había música de Rojo abierta?
    except (ValueError, IndexError):
        return True


def conectar_apps():
    """Abre la página «Conectar con Rojo» en tu Chrome de siempre (donde viven tus apps).
    (Chrome no deja que otro programa abra su configuración: por eso la página explica dónde está el permiso.)"""
    import apps
    abrir_url(apps.PAGINA_CONECTAR)
    return ("Te abrí la página para conectar tus apps. Toca Conectar con Rojo y, cuando Chrome pregunte, "
            "dale Permitir. Si no pregunta, la página te dice dónde activarlo.")


# ----------------------------------------------------------- ventanas de Windows
def ventanas_detalle():
    """[(id, título, clase)] de las ventanas abiertas que de verdad se ven, de la de más adelante a la de más atrás.
    Windows 11 tiene ventanas «escondidas» (apps suspendidas como Configuración): esas no cuentan."""
    if not EN_WINDOWS:
        return []
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    lista = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cada(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            largo = user32.GetWindowTextLengthW(hwnd)
            if largo:
                oculta = ctypes.c_int(0)
                try:
                    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(oculta), ctypes.sizeof(oculta))
                except Exception:
                    pass
                if not oculta.value:
                    buf = ctypes.create_unicode_buffer(largo + 1)
                    user32.GetWindowTextW(hwnd, buf, largo + 1)
                    clase = ctypes.create_unicode_buffer(256)
                    user32.GetClassNameW(hwnd, clase, 256)
                    if buf.value not in ("Program Manager",):
                        lista.append((hwnd, buf.value, clase.value))
        return True
    user32.EnumWindows(cada, 0)
    return lista


def ventanas():
    """[(id, título)] de las ventanas abiertas."""
    return [(h, t) for h, t, _ in ventanas_detalle()]


def al_frente(hwnd) -> bool:
    """Pone una ventana adelante (la restaura si estaba minimizada)."""
    if not EN_WINDOWS:
        return False
    import ctypes
    import time as reloj
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                   # SW_RESTORE
    tecla_combinada(0x12)                            # un toque de Alt: Windows deja pasar la ventana al frente
    user32.SetForegroundWindow(hwnd)
    reloj.sleep(0.35)
    return user32.GetForegroundWindow() == hwnd


def es_de_rojo(titulo: str):
    """La pantalla de Rojo y su ventana negra no se cierran nunca por voz."""
    asistente = config().get("asistente", "Rojo")
    return (titulo.strip() == asistente or titulo.startswith(("Jarvis (no cierres", "Rojo (no cierres"))
            or "127.0.0.1:8765" in titulo)


NOMBRES_VENTANA = {"musica": "YouTube Music", "youtube music": "YouTube Music", "youtube": "YouTube",
                   "word": "Word", "excel": "Excel", "powerpoint": "PowerPoint", "calculadora": "Calculadora",
                   "bloc de notas": "Bloc de notas", "focus flow": "Focus", "whatsapp": "WhatsApp",
                   "gmail": "Gmail", "correo": "Gmail", "calendario": "Google Calendar", "spotify": "Spotify",
                   "explorador": "Explorador", "chrome": "Google Chrome", "edge": "Edge"}


NAVEGADORES = ("google chrome", "microsoft edge", "microsoft\u200b edge", "brave", "opera", "mozilla firefox")
CARPETAS = r"(explorador( de archivos)?|archivos|carpetas?|la carpeta)"


def es_navegador(titulo: str) -> bool:
    t = titulo.lower()
    return any(t.endswith(" - " + n) or t.endswith(" — " + n) for n in NAVEGADORES)


def plan_cerrar(que: str, lista, ultimo=None):
    """Qué cerrar (se puede probar sin Windows). lista: [(id, título, clase)], la primera es la de más adelante.
    Devuelve [("musica",)], [("pestana", id), ("cerrar", id)…] o [("nada", mensaje)]."""
    t = limpiar(que)
    t = re.sub(r"^(el|la|los|las|mi|mis|esa|ese|esta|este|eso|esto|a|al)\s+(?=\S)", "", t).strip()
    if re.search(r"\b(musica|cancion|canciones|youtube music)\b", t):
        return [("musica",)]
    propias = [v for v in lista if not es_de_rojo(v[1])]
    if not t or re.fullmatch(r"(eso|esto|lo|ventana|pestana|esta ventana|esta pestana|todo eso)", t):
        objetivo = next((v for v in propias if ultimo and limpiar(ultimo) in limpiar(v[1])), None) or \
            (propias[0] if propias else None)
        if not objetivo:
            return [("nada", "No veo ninguna ventana para cerrar.")]
        tab = "pestana" in t or es_navegador(objetivo[1])
        return [("pestana" if tab else "cerrar", objetivo[0])]
    buscado = next((v for k, v in NOMBRES_VENTANA.items() if re.search(rf"\b{k}\b", t)), t)
    if re.fullmatch(CARPETAS, t):
        coinciden = [v for v in propias if v[2] == "CabinetWClass"]
    else:
        coinciden = [v for v in propias if limpiar(buscado) in limpiar(v[1])]
    if not coinciden:
        return [("nada", f"No encontré {que.strip() or 'eso'} abierto. Si es una pestaña, ponla al frente y dime: "
                         "cierra la pestaña.")]
    pide_navegador = any(n.startswith(limpiar(buscado)) for n in NAVEGADORES)
    return [("pestana" if es_navegador(v[1]) and not pide_navegador else "cerrar", v[0]) for v in coinciden]


def cerrar(que: str):
    """«Cierra Word», «cierra la pestaña», «ciérralo», «cierra la música». Las pestañas del navegador se cierran
    de a una (Ctrl + W), nunca toda la ventana con tus otras pestañas."""
    if plan_cerrar(que, [])[0][0] == "musica":
        return parar_musica()
    if not EN_WINDOWS:
        return "Eso solo funciona en Windows."
    import ctypes
    import time as reloj
    user32 = ctypes.windll.user32
    lista = ventanas_detalle()
    titulos = {h: ti for h, ti, _ in lista}
    if ULTIMO.get("aparte") and ULTIMO.get("titulo") == "YouTube Music" and \
            re.fullmatch(r"\s*(eso|esto|lo|la ventana|ventana)?\s*", limpiar(que)):
        return parar_musica()                            # «ciérralo» justo después de poner música
    plan = plan_cerrar(que, lista, ULTIMO.get("titulo"))
    if plan[0][0] == "musica" or (ULTIMO.get("aparte") and limpiar(que).strip() in ("youtube", "youtube music")):
        return parar_musica()
    if plan[0][0] == "nada":
        return plan[0][1]
    cerradas, pestanas = [], 0
    for accion, hwnd in plan:
        if accion == "pestana":
            if al_frente(hwnd):
                tecla_combinada(0x11, 0x57)              # Ctrl + W: solo esa pestaña
                pestanas += 1
        else:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)      # WM_CLOSE: como apretar la X
            cerradas.append(hwnd)
    ULTIMO["titulo"] = None
    if cerradas:
        reloj.sleep(1.5)
        siguen = [titulos[h] for h in cerradas if user32.IsWindow(h) and user32.IsWindowVisible(h)]
        if siguen:
            return (f"Le pedí cerrar {siguen[0][:40]}, pero sigue abierto: seguro te pregunta si quieres guardar. "
                    "Míralo en la pantalla.")
    if pestanas and not cerradas:
        return "Listo, cerré la pestaña." if pestanas == 1 else f"Listo, cerré {pestanas} pestañas."
    if not cerradas and not pestanas:
        return "No pude poner esa ventana al frente para cerrarla. Tócala y dime otra vez: cierra la pestaña."
    return "Listo, cerrado."


def parar_musica():
    """«Stop», «para la música»: cierra la música que puso Rojo. Si la música es de otro lado (Spotify, tu
    YouTube), la pausa con la tecla de música."""
    if not EN_WINDOWS:
        return "Eso solo funciona en Windows."
    if cerrar_aparte():
        ULTIMO["titulo"] = None
        return "Listo, paré la música."
    tecla("pausa")
    return "Listo, la pausé."


ACCIONES_PC = {
    "minimizar_todo": lambda: tecla_combinada(0x5B, 0x44),          # Windows + D
    "captura_pantalla": lambda: tecla_combinada(0x5B, 0x2C),        # Windows + ImprPant
    "bloquear": lambda: subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"]) and True,
    "subir_volumen": lambda: tecla("subir", 5),
    "bajar_volumen": lambda: tecla("bajar", 5),
    "silenciar": lambda: tecla("silencio"),
    "pausar_musica": lambda: tecla("pausa"),
    "parar_musica": lambda: parar_musica(),
    "siguiente_cancion": lambda: tecla("siguiente"),
    "cancion_anterior": lambda: tecla("anterior"),
    "cerrar_lo_ultimo": lambda: cerrar("eso"),
}


def controlar_pc(accion: str):
    if not EN_WINDOWS:
        return "Eso solo funciona en Windows."
    hacer = ACCIONES_PC.get(accion)
    if not hacer:
        return f"No sé hacer {accion}. Puedo: {', '.join(ACCIONES_PC)}."
    resultado = hacer()
    return resultado if isinstance(resultado, str) else "Listo."


def tecla_combinada(*codigos):
    """Aprieta varias teclas juntas (ej. Windows + D) y las suelta."""
    if not EN_WINDOWS:
        return False
    import ctypes
    for c in codigos:
        ctypes.windll.user32.keybd_event(c, 0, 0, 0)
    for c in reversed(codigos):
        ctypes.windll.user32.keybd_event(c, 0, 2, 0)
    return True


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
    if ULTIMO.get("aparte"):
        cerrar_aparte()                                   # una sola música a la vez
    if video:
        abrir_aparte(f"https://music.youtube.com/watch?v={video}", "YouTube Music")
    else:
        abrir_aparte("https://music.youtube.com/search?q=" + urllib.parse.quote(que), "YouTube Music")
    return f"Poniendo {que}."


# ----------------------------------------------------------------- calendario
def eventos_entre(desde: datetime.date, dias=1):
    """[(fecha, 'HH:MM' o 'todo el día', nombre, inicio_datetime_o_None)] de tu Google Calendar.
    Con el puente de Google, al instante; si no, por la dirección iCal (que Google actualiza con retraso)."""
    import puente
    if puente.conectado():
        try:
            return puente.eventos_entre(desde, dias)
        except Exception as e:
            print(f"   (El puente no respondió: {str(e)[:80]}. Uso la dirección iCal.)")
    url = config().get("calendario")
    if not url:
        return None
    import icalendar
    import recurring_ical_events
    cal = icalendar.Calendar.from_ical(leer_url(url, timeout=15))
    zona = datetime.datetime.now().astimezone().tzinfo
    inicio = datetime.datetime.combine(desde, datetime.time.min, zona)
    fin = inicio + datetime.timedelta(days=dias)
    eventos = []
    for ev in recurring_ical_events.of(cal).between(inicio, fin):
        cuando = ev.get("DTSTART").dt
        nombre = str(ev.get("SUMMARY", "Sin título"))
        if isinstance(cuando, datetime.datetime):
            cuando = cuando.astimezone(zona)
            eventos.append((cuando.date(), cuando.strftime("%H:%M"), nombre, cuando))
        else:
            eventos.append((cuando, "todo el día", nombre, None))
    return sorted(eventos, key=lambda e: (e[0], "00:00" if e[1] == "todo el día" else e[1]))


def eventos_del_dia(dia: datetime.date):
    eventos = eventos_entre(dia, 1)
    return None if eventos is None else [(h, n) for _, h, n, _ in eventos]


DIAS_SIN_TILDE = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]


def que_dia(t: str):
    """De la frase saca (fecha, cuántos días, cómo decirlo)."""
    hoy = datetime.date.today()
    t = re.sub(r"\b(en|de|por) la (manana|tarde|noche)\b", " ", t)     # «hoy en la mañana» no es «mañana»
    if "semana" in t:
        return hoy, 7, "esta semana"
    if "pasado manana" in t:
        return hoy + datetime.timedelta(days=2), 1, "pasado mañana"
    if "manana" in t:
        return hoy + datetime.timedelta(days=1), 1, "mañana"
    for i, d in enumerate(DIAS_SIN_TILDE):
        if re.search(rf"\b{d}\b", t):
            adelante = (i - hoy.weekday()) % 7
            fecha = hoy + datetime.timedelta(days=adelante)
            return fecha, 1, "hoy" if adelante == 0 else f"el {DIAS[i]} {fecha.day}"
    return hoy, 1, "hoy"


def leer_agenda(t: str):
    desde, dias, cual = que_dia(t)
    try:
        eventos = eventos_entre(desde, dias)
    except Exception:
        return "No pude leer tu calendario. Revisa tu internet."
    if eventos is None:
        return "Todavía no conectas tu Google Calendar: jarvis punto bat, opción 15 (el puente de Google)."
    if not eventos:
        return f"No tienes nada en tu calendario para {cual}. Día libre." if dias == 1 else \
               "No tienes nada en tu calendario esta semana."
    partes = []
    for fecha, h, n, _ in eventos:
        dia = f"el {DIAS[fecha.weekday()]} {fecha.day}, " if dias > 1 else ""
        partes.append(f"{dia}a las {hora_hablada(h)}, {n}" if h != "todo el día" else f"{dia}todo el día, {n}")
    return f"Para {cual} tienes {len(eventos)}: " + "; ".join(partes) + "."


def crear_evento(titulo: str, fecha: str, hora: str = "", duracion_min: int = 60):
    """Con el puente: lo agenda directo. Sin el puente: abre Google Calendar con el evento escrito (tú le das Guardar)."""
    import puente
    if puente.conectado():
        try:
            return puente.crear_evento(titulo, fecha, hora, duracion_min)
        except Exception as e:
            print(f"   (El puente no respondió: {str(e)[:80]}. Te abro Google Calendar.)")
    dia = datetime.date.fromisoformat(fecha)
    if hora:
        inicio = datetime.datetime.combine(dia, datetime.time.fromisoformat(hora))
        fin = inicio + datetime.timedelta(minutes=int(duracion_min or 60))
        fechas = f"{inicio:%Y%m%dT%H%M%S}/{fin:%Y%m%dT%H%M%S}"
        cuando = f"el {DIAS[dia.weekday()]} {dia.day} a las {hora_hablada(hora)}"
    else:
        fechas = f"{dia:%Y%m%d}/{dia + datetime.timedelta(days=1):%Y%m%d}"
        cuando = f"el {DIAS[dia.weekday()]} {dia.day}"
    abrir_url("https://calendar.google.com/calendar/render?action=TEMPLATE&text="
              + urllib.parse.quote(titulo) + "&dates=" + fechas)
    return f"Te abrí Google Calendar con «{titulo}» {cuando}. Revisa y dale Guardar."


def aviso_que_toca(faltan, antes, ya_avisados):
    """Con cuántos minutos avisar ahora (o None). Si se pasó el de 30, igual avisa con el de 10."""
    for m in sorted(antes):                          # del más cercano al más lejano
        if 0 < faltan <= m:
            return None if m in ya_avisados else m
    return None


def vigilar_agenda():
    """Cada minuto revisa tu calendario y te avisa con voz antes de cada evento (30 y 10 minutos antes)."""
    import time as reloj
    import modos
    avisados = {}                                    # (evento, inicio) -> minutos ya avisados
    recordados = set()                               # recordatorios ⏰ ya dichos
    while True:
        try:
            antes = config().get("aviso_minutos", [30, 10])
            ahora = datetime.datetime.now().astimezone()
            eventos = eventos_entre(ahora.date(), 1)
            AL_LEER_AGENDA(eventos)
            for fecha, h, titulo, inicio in eventos or []:
                if inicio is None:
                    continue
                if titulo.startswith("⏰"):                # un recordatorio: se dice a su hora, no 30 y 10 minutos antes
                    clave = (titulo, inicio.strftime("%Y-%m-%dT%H:%M"))
                    faltan = (inicio - ahora).total_seconds() / 60
                    if -3 < faltan <= 0.5 and clave not in recordados and clave not in RECORDATORIOS_PROPIOS:
                        recordados.add(clave)             # lo pusiste en el celular (o Rojo se reinició)
                        AVISAR(f"Te recuerdo: {titulo.lstrip('⏰').strip()}.")
                    continue
                faltan = (inicio - ahora).total_seconds() / 60
                clave = (titulo, inicio.isoformat())
                ya = avisados.setdefault(clave, set())
                m = aviso_que_toca(faltan, antes, ya)
                if m is not None and not modos.callado():          # después de «buenas noches», hasta las 6
                    ya.update(x for x in antes if x >= m)    # los más lejanos ya no tienen sentido
                    quien = f"{nombre_usuario_corto()}, " if nombre() else ""
                    AVISAR(f"{quien}en {max(1, round(faltan))} minutos tienes {titulo}, "
                           f"a las {hora_hablada(h)}.")
        except Exception as e:
            print(f"   (No pude revisar la agenda: {e})")
        reloj.sleep(60)


def nombre_usuario_corto():
    n = nombre()
    return n[:1].upper() + n[1:] if n else ""


# ----------------------------------------------------------------- clima
CLIMA = {0: "despejado", 1: "casi despejado", 2: "parcialmente nublado", 3: "nublado",
         45: "con neblina", 48: "con neblina", 51: "con llovizna", 53: "con llovizna",
         55: "con llovizna fuerte", 61: "con lluvia ligera", 63: "con lluvia", 65: "con lluvia fuerte",
         71: "con nieve", 80: "con chubascos", 81: "con chubascos", 82: "con chubascos fuertes",
         95: "con tormenta", 96: "con tormenta y granizo", 99: "con tormenta y granizo"}


def hora_hablada(hhmm: str) -> str:
    """'18:45' -> '6:45 de la tarde'; '07:00' -> '7 de la mañana'."""
    h, m = (int(x) for x in hhmm.split(":"))
    parte = ("de la noche" if h == 0 else "de la mañana" if h < 12 else "del mediodía" if h == 12 else
             "de la tarde" if h < 19 else "de la noche")
    h12 = h % 12 or 12
    return f"{h12}{':' + f'{m:02d}' if m else ''} {parte}"


# Estaciones meteorológicas reales (aeropuertos) para medir la temperatura de verdad, no estimada.
ESTACIONES = {"cochabamba": "SLCB", "santa cruz": "SLVR", "la paz": "SLLP", "el alto": "SLLP",
              "sucre": "SLAL", "tarija": "SLTJ", "oruro": "SLOR", "potosi": "SLPO",
              "lima": "SPJC", "arequipa": "SPQU", "cusco": "SPZO", "trujillo": "SPRU"}
NUBES = {"SKC": "despejado", "CLR": "despejado", "NSC": "despejado", "CAVOK": "despejado", "NCD": "despejado",
         "FEW": "casi despejado", "SCT": "parcialmente nublado", "BKN": "mayormente nublado", "OVC": "nublado"}


def medir_estacion(lugar: str):
    """Lo que mide AHORA la estación del aeropuerto (reporte METAR, cada hora). None si no hay."""
    codigo = ESTACIONES.get(limpiar(lugar))
    if not codigo:
        return None
    datos = json.loads(leer_url(f"https://aviationweather.gov/api/data/metar?ids={codigo}&format=json"))
    if not datos:
        return None
    obs = datos[0]
    temp = obs.get("temp")
    if temp is None:
        m = re.search(r" (M?\d{2})/(M?\d{2})? ", obs.get("rawOb", ""))
        temp = int(m.group(1).replace("M", "-")) if m else None
    if temp is None:
        return None
    capas = [c.get("cover") for c in (obs.get("clouds") or []) if c.get("cover")]
    orden = ["SKC", "CLR", "NSC", "CAVOK", "NCD", "FEW", "SCT", "BKN", "OVC"]
    peor = max(capas, key=lambda c: orden.index(c) if c in orden else 0) if capas else "CLR"
    cielo = NUBES.get(peor, "parcialmente nublado")
    tiempo = obs.get("wxString") or ""
    if "TS" in tiempo:
        cielo += ", con tormenta"
    elif any(x in tiempo for x in ("RA", "DZ", "SH")):
        cielo += ", con llovizna" if "DZ" in tiempo or tiempo.startswith("-") else ", con lluvia"
    else:
        cielo += ", sin lluvia"
    return round(temp), cielo


def pronostico_datos(lugar: str):
    geo = json.loads(leer_url("https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name="
                              + urllib.parse.quote(lugar)))
    if not geo.get("results"):
        return None, None
    g = geo["results"][0]
    datos = json.loads(leer_url(
        "https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=2"
        f"&latitude={g['latitude']}&longitude={g['longitude']}"
        "&current=temperature_2m,precipitation,weather_code,cloud_cover"
        "&hourly=temperature_2m,precipitation_probability"
        "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"))
    return g["name"], datos


def clima(lugar: str, detalle=False, rango=True):
    """Corto: cómo está AHORA y la mínima/máxima de hoy. Con detalle: el pronóstico de las próximas horas."""
    nombre_lugar, datos = pronostico_datos(lugar)
    if not datos:
        return f"No encontré la ciudad {lugar}."
    ahora, dia, horas = datos["current"], datos["daily"], datos["hourly"]
    medido = None
    try:
        medido = medir_estacion(lugar)
    except Exception:
        pass
    if medido:
        temp, cielo = medido
    else:
        temp = round(ahora["temperature_2m"])
        nubes = ahora.get("cloud_cover", 50)
        cielo = "despejado" if nubes < 20 else "parcialmente nublado" if nubes < 60 else "nublado"
        cielo += ", con lluvia" if ahora.get("precipitation", 0) >= 0.2 else ", sin lluvia"
    texto = f"En {nombre_lugar} hay {temp} grados, {cielo}."
    if rango or detalle:
        texto += f" Hoy entre {round(dia['temperature_2m_min'][0])} y {round(dia['temperature_2m_max'][0])} grados."
    if not detalle:
        return texto

    hora_actual = ahora["time"][:13]
    futuras = [(t, tp, p) for t, tp, p in zip(horas["time"], horas["temperature_2m"],
                                              horas["precipitation_probability"]) if t[:13] > hora_actual]
    partes = [texto]
    for n in (1, 3):
        if len(futuras) >= n:
            t, tp, p = futuras[n - 1]
            lluvia = "sin lluvia" if (p or 0) < 30 else f"{p} por ciento de probabilidad de lluvia"
            partes.append(f"En {'una hora' if n == 1 else 'tres horas'}, unos {round(tp)} grados, {lluvia}.")
    lluviosa = next(((t, p) for t, _, p in futuras[:12] if (p or 0) >= 50), None)
    partes.append(f"Podría llover desde las {hora_hablada(lluviosa[0][11:16])}." if lluviosa
                  else "No se espera lluvia en las próximas horas.")
    partes.append(f"Mañana, entre {round(dia['temperature_2m_min'][1])} y {round(dia['temperature_2m_max'][1])} grados, "
                  f"con {dia['precipitation_probability_max'][1]} por ciento de probabilidad de lluvia.")
    return " ".join(partes)


# ----------------------------------------------------------------- recordatorios
def recordar_en(minutos: float, que: str, a_las: datetime.datetime = None):
    """Rojo te lo dice en la laptop a esa hora. Con el puente, además queda en tu Google Calendar con aviso:
    así te suena el celular aunque no estés en la laptop (o aunque Rojo se haya apagado)."""
    que = que.strip() or "lo que me pediste"

    def sonar():
        AVISAR(f"Te recuerdo: {que}.")
    threading.Timer(minutos * 60, sonar).start()
    import puente
    en_celular = ""
    if puente.conectado() and minutos >= 1:
        momento = a_las or datetime.datetime.now() + datetime.timedelta(minutes=minutos)

        RECORDATORIOS_PROPIOS.add((f"⏰ {que}", momento.strftime("%Y-%m-%dT%H:%M")))

        def agendar():
            try:
                puente.llamar("crear_evento", titulo=f"⏰ {que}", inicio=momento.astimezone().isoformat(),
                              fin=(momento + datetime.timedelta(minutes=15)).astimezone().isoformat(), aviso=0)
                puente._cache.clear()
            except Exception as e:
                print(f"   (No pude poner el recordatorio en tu Google Calendar: {str(e)[:80]})")
        threading.Thread(target=agendar, daemon=True).start()
        en_celular = " También te suena en el celular."
    if a_las:
        hoy = datetime.date.today()
        dia = ("hoy" if a_las.date() == hoy else "mañana" if a_las.date() == hoy + datetime.timedelta(days=1)
               else f"el {DIAS[a_las.weekday()]} {a_las.day}")
        return f"Listo. Te recuerdo {que} {dia} a las {hora_hablada(a_las.strftime('%H:%M'))}.{en_celular}"
    cuando = f"{round(minutos)} minuto{'s' if round(minutos) != 1 else ''}" if minutos >= 1 else "unos segundos"
    return f"Listo. En {cuando} te recuerdo {que}.{en_celular}"


def quitar_partes(original: str, patrones) -> str:
    """Borra de lo que dijiste (con tildes) las partes que calzan con los patrones (que se buscan sin tildes)."""
    letras = list(original)
    alineado = list(alinear(original))
    for patron in patrones:                           # en orden: lo que ya se borró no estorba al siguiente
        for m in list(re.finditer(patron, "".join(alineado))):
            for i in range(m.start(), m.end()):
                letras[i] = alineado[i] = " "
    return " ".join("".join(letras).split()).strip(" .,;:¿?¡!")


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
            abrir_url(url, ventana_nueva=True, titulo=NOMBRES_VENTANA.get(nombre, nombre))
            return f"Abriendo {nombre}."
    for nombre, programa in PROGRAMAS.items():
        if nombre in que:
            if not EN_WINDOWS:
                return "Eso solo funciona en Windows."
            try:
                os.startfile(programa)
                ULTIMO["titulo"] = NOMBRES_VENTANA.get(nombre, nombre)
                return f"Abriendo {nombre}."
            except OSError:
                return f"No encontré {nombre} en tu laptop."
    return None


# ----------------------------------------------------------------- WhatsApp
WHATSAPP = {"preparado": 0.0, "para": ""}          # el último mensaje que Rojo dejó listo


def normalizar_numero(texto: str):
    """'71234567' -> '+59171234567' (Bolivia), '987654321' -> '+51987654321' (Perú). None si no parece un número."""
    digitos = re.sub(r"\D", "", texto or "")
    if len(digitos) == 11 and digitos.startswith(("591", "51")):
        return "+" + digitos
    if len(digitos) == 8 and digitos[0] in "67":
        return "+591" + digitos
    if len(digitos) == 9 and digitos[0] == "9":
        return "+51" + digitos
    if texto.strip().startswith("+") and 10 <= len(digitos) <= 15:
        return "+" + digitos
    return None


def numero_legible(numero: str) -> str:
    """'+59171234567' -> '+591 7123 4567'; '+51987654321' -> '+51 987 654 321'."""
    if numero.startswith("+591") and len(numero) == 12:
        return f"+591 {numero[4:8]} {numero[8:]}"
    if numero.startswith("+51") and len(numero) == 12:
        return f"+51 {numero[3:6]} {numero[6:9]} {numero[9:]}"
    return numero


def contactos():
    return config().get("contactos", {})


def nombre_contacto(texto: str) -> str:
    t = limpiar(texto)
    t = re.sub(r"^(a|al|para|de)\s+", "", t)
    t = re.sub(r"^(mi|mis)\s+", "", t)
    return t.strip()


def nombre_bonito(texto: str) -> str:
    """'mi Mamá:' -> 'Mamá' (como lo dijiste, sin «mi», «a», «para»)."""
    t = re.sub(r"^\s*((a|al|para|de)\s+)?((mi|mis)\s+)?", "", texto.strip(), flags=re.IGNORECASE)
    t = t.strip(" .,:;¿?¡!")
    return t[:1].upper() + t[1:]


def guardar_contacto(nombre: str, numero: str):
    numero_ok = normalizar_numero(numero)
    clave = nombre_contacto(nombre)
    if not numero_ok or not clave:
        return "No entendí bien el número. Dímelo con todos sus dígitos, por ejemplo: guarda el número de mi mamá, 71234567."
    todos = contactos()
    todos[clave] = {"nombre": nombre_bonito(nombre), "numero": numero_ok}
    guardar_config(contactos=todos)
    import puente
    if puente.conectado():
        puente.sincronizar_de_fondo()                # para que tu celular también lo tenga
    return f"Listo, guardé a {nombre_bonito(nombre)} con el número {numero_legible(numero_ok)}."


def buscar_contacto(nombre: str):
    import difflib
    clave = nombre_contacto(nombre)
    todos = contactos()
    if clave and clave not in todos:
        import puente
        if puente.conectado():                       # quizás lo guardaste desde el celular
            try:
                todos = puente.sincronizar_contactos()
            except Exception:
                pass
    if clave in todos:
        return todos[clave]
    parecidos = [k for k in todos if clave and (k.startswith(clave) or clave.startswith(k))]
    if len(parecidos) == 1:
        return todos[parecidos[0]]
    cercano = difflib.get_close_matches(clave, list(todos), n=1, cutoff=0.75)
    return todos[cercano[0]] if cercano else None


def abrir_whatsapp(numero, mensaje):
    texto = urllib.parse.quote(mensaje)
    telefono = (numero or "").lstrip("+")
    app = f"whatsapp://send?phone={telefono}&text={texto}" if telefono else f"whatsapp://send?text={texto}"
    web = (f"https://web.whatsapp.com/send?phone={telefono}&text={texto}" if telefono
           else f"https://web.whatsapp.com/send?text={texto}")
    if config().get("whatsapp", "app") == "app" and EN_WINDOWS:
        try:
            os.startfile(app)                        # WhatsApp de escritorio
            return
        except OSError:
            pass
    abrir_url(web, ventana_nueva=True, titulo="WhatsApp")


def whatsapp(para: str, mensaje: str):
    """Deja el mensaje escrito en WhatsApp. NO lo envía solo: tú dices «envíalo» o le das Enter."""
    import time as reloj
    mensaje = (mensaje or "").strip()
    if not mensaje:
        return "¿Qué le digo?"
    contacto = buscar_contacto(para) if para else None
    abrir_whatsapp(contacto["numero"] if contacto else None, mensaje)
    WHATSAPP.update(preparado=reloj.time(), para=contacto["nombre"] if contacto else "")
    if contacto:
        return f"Te dejé el mensaje para {contacto['nombre']}: «{mensaje}». ¿Lo envío? Dime «envíalo»."
    quien = nombre_bonito(para) if para else ""
    return (f"No tengo guardado el número de {quien or 'esa persona'}: te abrí WhatsApp con el mensaje para que elijas "
            f"a quién. Para la próxima, dime: guarda el número de {quien or 'tu contacto'}, y el número.")


def enviar_whatsapp():
    """Envía el mensaje que Rojo dejó listo hace poco (aprieta Enter en la ventana de WhatsApp)."""
    import time as reloj
    if reloj.time() - WHATSAPP["preparado"] > 300:
        return "No tengo ningún mensaje listo para enviar. Primero dime a quién y qué le escribo."
    if not EN_WINDOWS:
        return "Eso solo funciona en Windows."
    import ctypes
    ventana = next(((h, t) for h, t in ventanas() if "whatsapp" in t.lower() and not es_de_rojo(t)), None)
    if not ventana:
        return "No encuentro la ventana de WhatsApp abierta. Dale Enter tú, por favor."
    user32 = ctypes.windll.user32
    tecla_combinada(0x12)                            # un toque de Alt: Windows deja pasar la ventana al frente
    user32.SetForegroundWindow(ventana[0])
    reloj.sleep(0.4)
    if user32.GetForegroundWindow() != ventana[0]:
        return "No pude poner WhatsApp al frente. Dale Enter tú, por favor."
    tecla_combinada(0x0D)                            # Enter
    WHATSAPP["preparado"] = 0.0
    return f"Enviado{' a ' + WHATSAPP['para'] if WHATSAPP['para'] else ''}."


# ----------------------------------------------------------------- el reconocedor
def ejecutar(texto: str):
    """Si la frase es una orden conocida, la cumple y devuelve lo que Jarvis dice."""
    t = limpiar(texto)

    # WhatsApp: "mándale a mi mamá que ya salí", "envíalo", "guarda el número de mi mamá: 71234567"
    if re.fullmatch(r"(rojo\s+)?(si\s+)?(envialo|mandalo|envia(lo)? ya|si envia|dale enviar|enviar mensaje)", t):
        return enviar_whatsapp()
    original = unicodedata.normalize("NFC", texto)
    alineado = alinear(original)                      # mismo largo que lo que dijiste: así se copia igualito
    m = re.search(r"\bguarda(r|me)?\s+(el\s+)?(numero|contacto|celular|telefono)\s+de\s+(?P<quien>.+?)\s*:?\s*"
                  r"(es\s+)?(?P<num>\+?\d[\d\s-]{6,}\d)\W*$", alineado)
    if m:
        return guardar_contacto(original[m.start("quien"):m.end("quien")], m.group("num"))
    m = re.search(r"\b(mandale|manda|enviale|envia|escribele|escribe|dile)\s+(un\s+)?(mensaje\s+|whatsapp\s+|wasap\s+|wsp\s+)?"
                  r"(a|al|para)\s+(?P<quien>.+?)\s+(por (whatsapp|wasap)\s+)?(que|diciendo|dile que|:)\s*(?P<msg>\S.*)$",
                  alineado)
    if m:
        mensaje = original[m.start("msg"):].strip().rstrip(".").strip()
        return whatsapp(m.group("quien"), mensaje[:1].upper() + mensaje[1:])

    # Agenda y Gmail por el puente de Google: «borra el práctico de mi agenda», «mueve la reunión al viernes a
    # las 10», «sí» (para confirmar), «¿tengo correos nuevos?», «resúmeme mis correos»
    import puente
    respuesta_puente = puente.orden(t)
    if respuesta_puente:
        return respuesta_puente

    # Recordatorios: "recuérdame en 20 minutos sacar la ropa", "recuérdame a las 8 de la noche llamar a mi mamá"
    if "recuerdame" in t or "avisame" in t:
        original = unicodedata.normalize("NFC", texto)
        inicio = re.search(r"\b(recuerdame|avisame)\b", alinear(original))
        resto = original[inicio.end():] if inicio else original
        minutos = minutos_en(t)
        if minutos:
            que = quitar_partes(resto, [r"(dentro de |en )?(\d+|un|una|media|dos|tres|cuatro|cinco|seis|siete|ocho|"
                                        r"nueve|diez|quince|veinte|treinta|cuarenta|sesenta)\s+(minutos?|min|horas?|"
                                        r"segundos?)\b", r"(dentro de |en )?media hora"])
            return recordar_en(minutos, re.sub(r"^(que|de|para)\s+", "", que, flags=re.IGNORECASE))
        import puente
        _, dia, horas = puente._leer_frase(t)
        if horas:
            ahora = datetime.datetime.now()
            a_las = datetime.datetime.combine(dia or ahora.date(), datetime.time.fromisoformat(horas[0]))
            if a_las <= ahora and dia is None:
                otra = next((h for h in horas[1:] if datetime.datetime.combine(ahora.date(),
                             datetime.time.fromisoformat(h)) > ahora), None)    # «a las 8» y ya pasaron las 8 a. m.
                a_las = (datetime.datetime.combine(ahora.date(), datetime.time.fromisoformat(otra)) if otra
                         else a_las + datetime.timedelta(days=1))
            if a_las <= ahora:
                return "Esa hora ya pasó. ¿Para cuándo te lo recuerdo?"
            if a_las > ahora:
                que = quitar_partes(resto, [puente.HORA_RE, puente.MEDIODIA_RE, puente.PARTE_DEL_DIA, puente.DIA_RE,
                                            r"\b(hoy|el)\b(?=\s*$)"])
                que = re.sub(r"^(que|de|para|el|la)\s+", "", que, flags=re.IGNORECASE)
                return recordar_en((a_las - ahora).total_seconds() / 60, que, a_las)

    # Diagnóstico, informe para mandar y novedades
    import diagnostico
    respuesta_diagnostico = diagnostico.preguntar(t)
    if respuesta_diagnostico:
        return respuesta_diagnostico

    # Rojo de bolsillo: «conecta mi celular» muestra el código QR
    if (re.search(r"\b(conecta|conectar|conectame|vincula|vincular)\b.*\b(celular|telefono|movil)\b", t)
            or re.search(r"\b(rojo|tu|te)\s+en\s+(mi|el)\s+(celular|telefono|movil)\b", t)
            or re.search(r"\b(instala(te)?|pasate|ponte)\b.*\b(celular|telefono|movil)\b", t)) and \
            not re.search(r"\b(whatsapp|mensaje|numero|llamada|llama)\b", t):
        import celular
        return celular.mostrar_qr()

    # Modos (estudio, examen, buenas noches), «¿qué hay en mi pantalla?» y buscar tus archivos
    import archivos
    import modos
    import ojos
    for respuesta in (modos.preguntar(t), ojos.preguntar(t, texto), archivos.preguntar(t)):
        if respuesta:
            return respuesta

    # Tus apuntes: "hazme 5 preguntas de hematología", "explícame la anemia según mis apuntes"
    import estudio
    respuesta_estudio = estudio.preguntar(t, texto)
    if respuesta_estudio:
        return respuesta_estudio

    # Word y Excel: "escribe en Word: …", "hazme un documento sobre …", "arma una tabla de …", "anota en Excel: …"
    import oficina
    respuesta_oficina = oficina.preguntar(t, texto)
    if respuesta_oficina:
        return respuesta_oficina

    # Volumen
    if re.search(r"\b(sube|subele|baja|bajale)\b.*\b(musica|cancion)\b", t):
        t = t + " volumen"                             # «baja la música» = baja el volumen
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

    # Cerrar: "cierra la música", "cierra la pestaña", "ciérralo", "cierra Word"
    m = re.search(r"\b(cierra|cierrala|cierralo|cierrame|cerrar)\b\s*(.*)", t)
    if m:
        return cerrar(m.group(2))

    # Escritorio, capturas y carpetas
    if re.search(r"\bminimiza|esconde (todo|las ventanas)|muestra(me)? el escritorio|ve al escritorio|quita todo de la pantalla", t):
        return "Listo." if tecla_combinada(0x5B, 0x44) else "Eso solo funciona en Windows."      # Windows + D
    if re.search(r"captura de pantalla|toma (una )?captura|screenshot", t):
        if tecla_combinada(0x5B, 0x2C):                                                         # Windows + ImprPant
            return "Captura guardada en Imágenes, carpeta Capturas de pantalla."
        return "Eso solo funciona en Windows."
    m = re.search(r"\babre (mis |la carpeta de |la carpeta )?(descargas|documentos|imagenes|escritorio|musica|videos)\b", t)
    if m and EN_WINDOWS:
        carpetas = {"descargas": "Downloads", "documentos": "Documents", "imagenes": "Pictures",
                    "escritorio": "Desktop", "musica": "Music", "videos": "Videos"}
        destino = documentos() if m.group(2) == "documentos" else Path.home() / carpetas[m.group(2)]
        os.startfile(str(destino))
        return f"Abriendo {m.group(2)}."

    # Buscar en Google o YouTube (abre el navegador)
    m = re.search(r"\bbusca(me)?\s+(.+?)\s+en\s+(google|youtube)$|\bbusca(me)?\s+en\s+(google|youtube)\s+(.+)", t)
    if m:
        que_buscar = m.group(2) or m.group(6)
        sitio = m.group(3) or m.group(5)
        url = ("https://www.youtube.com/results?search_query=" if sitio == "youtube"
               else "https://www.google.com/search?q=") + urllib.parse.quote(que_buscar)
        abrir_url(url, ventana_nueva=True, titulo="YouTube" if sitio == "youtube" else "Google")
        return f"Buscando {que_buscar} en {sitio}."

    # Controles de la música
    if re.search(r"\b(siguiente|pasa)\b.*\b(cancion|tema)\b|\bsiguiente cancion\b|^siguiente$", t):
        return "Siguiente." if tecla("siguiente") else "Eso solo funciona en Windows."
    if re.search(r"\b(anterior)\b", t) and ("cancion" in t or "tema" in t or t == "anterior"):
        return "Anterior." if tecla("anterior") else "Eso solo funciona en Windows."
    if re.fullmatch(r"(rojo\s+)?(stop|estop|stope|para|parala|paralo|parale|detente|detenla|deten|basta|ya basta|"
                    r"corta|cortala|apagala|callala)(\s+(la|esa)?\s*(musica|cancion))?( por favor)?", t) or \
            re.search(r"\b(para|parame|deten|detén|apaga|quita|quitame|corta|stop)\s+(la |esa |esta )?"
                      r"(musica|cancion|canciones)\b", t):
        return parar_musica()
    if re.search(r"\b(pausa|pausala|pon pausa)\b", t):
        return "Pausado." if tecla("pausa") else "Eso solo funciona en Windows."
    if re.search(r"\b(continua|reanuda|sigue la musica|quita la pausa|dale play|play)\b", t):
        return "Sigue la música." if tecla("pausa") else "Eso solo funciona en Windows."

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

    # Tus apps: "¿cómo va mi racha?", "¿cuánto gasté hoy?", "¿cuánto estudié?", "¿qué pagos tengo?"
    import apps
    if re.search(r"\bconecta(r|me)?\b.*\b(apps|aplicaciones)\b", t):
        return conectar_apps()
    respuesta_apps = apps.preguntar(t)
    if respuesta_apps:
        if respuesta_apps.startswith("Todavía no recibí nada"):
            abrir_url(apps.PAGINA_CONECTAR)
        return respuesta_apps

    # Focus Flow
    if "focus" in t or "pomodoro" in t or re.search(r"\bsesion de estudio\b", t):
        abrir_url(f"{SITIO}/focus-flow/")
        return "Abriendo Focus Flow. A darle con todo."

    # Calendario
    if re.search(r"\b(agenda|calendario|eventos|pendientes)\b|que tengo (hoy|manana|pasado|esta semana|la semana|"
                 r"el (lunes|martes|miercoles|jueves|viernes|sabado|domingo))|"
                 r"tengo algo (hoy|manana)|mis clases", t) and "abre" not in t \
            and not re.search(r"\b(agrega|anota|crea|pon|agendame|programa)\b", t):
        return leer_agenda(t)

    # Clima
    if re.search(r"\b(clima|temperatura|llover|llueve|lluvia|calor|frio)\b|que tiempo hace|como esta el tiempo", t):
        m = re.search(r"\ben\s+([a-z ]+)$", t)
        lugar = m.group(1).strip() if m and not re.fullmatch(
            r"la (manana|tarde|noche|calle|semana)|el (dia|fin de semana|camino)|un rato|una hora|casa|mi casa|la u|"
            r"la universidad", m.group(1).strip()) else ciudad()
        detalle = bool(re.search(r"llover|llueve|lluvia|pronostico|mas tarde|manana|en la tarde|en la noche|"
                                 r"va a hacer|mas informacion|detalle", t))
        try:
            return clima(lugar, detalle)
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


DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]


def saludo():
    """Corto: 'Buenas tardes, señor. Son las 1:52 de la tarde, lunes 30 de noviembre. En Cochabamba hay...'"""
    ahora = datetime.datetime.now()
    momento = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"
    quien = f", {nombre()}" if nombre() else ""
    partes = [f"{momento}{quien}. Son las {hora_hablada(f'{ahora:%H:%M}')}, "
              f"{DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]}."]
    try:
        partes.append(clima(ciudad(), rango=False))
    except Exception:
        pass
    partes.append(config().get("cierre_saludo", "¿Qué vamos a avanzar hoy?"))
    return " ".join(partes)


# ----------------------------------------------------------------- encender con Windows
def acceso_inicio(activar: bool):
    """Crea o borra el acceso directo de Jarvis en la carpeta Inicio de Windows."""
    if not EN_WINDOWS:
        return False
    destino = "[Environment]::GetFolderPath('Startup')+'\\Jarvis.lnk'"
    if activar:
        orden = (f"Get-ChildItem -LiteralPath '{CARPETA}' -File | Unblock-File; "
                 f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({destino}); "
                 f"$s.TargetPath=$env:ComSpec; $s.Arguments='/c \"\"{CARPETA / 'iniciar_jarvis.bat'}\"\"'; "
                 f"$s.WorkingDirectory='{CARPETA}'; "
                 f"$s.IconLocation='{CARPETA / 'jarvis.ico'}'; $s.WindowStyle=7; $s.Save()")
    else:
        orden = f"Remove-Item ({destino}) -ErrorAction SilentlyContinue"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", orden],
                       capture_output=True)
    return r.returncode == 0


def renovar_accesos():
    """Al arrancar: si Rojo ya se enciende con Windows, rehace ese acceso directo con la forma nueva
    (abre cmd.exe, que es de Windows, y por eso Windows ya no pregunta «Ejecutar»)."""
    if not EN_WINDOWS:
        return
    inicio = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/Jarvis.lnk"
    if inicio.exists():
        acceso_inicio(True)
    # El ícono del escritorio, igual (solo si ya existe).
    escritorio = "[Environment]::GetFolderPath('Desktop')+'\\Jarvis.lnk'"
    orden = (f"$d={escritorio}; if (Test-Path $d) {{ $s=(New-Object -ComObject WScript.Shell).CreateShortcut($d); "
             f"$s.TargetPath=$env:ComSpec; $s.Arguments='/c \"\"{CARPETA / 'iniciar_jarvis.bat'}\"\"'; "
             f"$s.WorkingDirectory='{CARPETA}'; $s.IconLocation='{CARPETA / 'jarvis.ico'}'; $s.WindowStyle=7; $s.Save() }}")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", orden], capture_output=True)
