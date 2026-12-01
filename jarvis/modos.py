"""
Modos de Rojo.

- Modo estudio («modo estudio», «vamos a estudiar»): abre Focus Flow y, mientras estudias, si pasas más de
  2 minutos en YouTube, Instagram, TikTok, Facebook, Netflix… te lo recuerda con cariño (como mucho cada 10
  minutos). Solo mira el TÍTULO de la ventana que tienes al frente: no guarda nada ni lo manda a ningún lado.
  «Es para estudiar» deja ese sitio en paz hasta que termines. «Terminé de estudiar» lo apaga.
- Modo examen («modo examen», «modo examen de hematología»): modo estudio + cuánto falta para tu examen (si está
  en tu agenda) + 5 preguntas de tus apuntes de ese tema.
- Buenas noches («buenas noches» desde las 9 de la noche, «me voy a dormir»): lo que tienes mañana y el clima,
  cierra la música, apaga la pantalla y Rojo no habla solo hasta las 6 de la mañana (los recordatorios que tú
  le pediste, sí). «Buenos días» te saluda con lo de hoy.
"""

import datetime
import re
import threading
import time

import poderes

ESTADO = {"modo": None, "desde": 0.0, "tema": "", "ultimo_aviso": 0.0, "distraido": None, "distraido_desde": 0.0,
          "permitidos": set()}
DECIR = print                     # jarvis.py lo cambia por la voz de Rojo (una sola vez)
DISTRAIDO_SEG = 120               # cuánto tiempo seguido en un sitio antes de avisarte
ENTRE_AVISOS_SEG = 600            # como mucho, un aviso cada 10 minutos
MAX_ESTUDIO_SEG = 6 * 3600        # si te olvidas de apagarlo, se apaga solo

SITIOS = [(r"\byoutube\b(?! music)", "YouTube"), (r"\binstagram\b", "Instagram"), (r"\btiktok\b", "TikTok"),
          (r"\bfacebook\b", "Facebook"), (r"\bnetflix\b", "Netflix"), (r"\btwitch\b", "Twitch"),
          (r"\breddit\b", "Reddit"), (r"\bpinterest\b", "Pinterest"), (r"\bdisney\+", "Disney+"),
          (r"\bprime video\b", "Prime Video"), (r"(/ x\b|\btwitter\b)", "X")]
FRASES = ["Oye, ¿{sitio} es para estudiar? Si no, te espero en Focus Flow.",
          "Llevas un ratito en {sitio}. ¿Volvemos a lo tuyo?",
          "Recordatorio amable: estamos en modo estudio. Si {sitio} es para la U, dime «es para estudiar»."]


def distraccion(titulo: str):
    t = (titulo or "").lower()
    if "127.0.0.1:8765" in t:                          # la pantalla de Rojo
        return None
    return next((nombre for patron, nombre in SITIOS if re.search(patron, t)), None)


def ventana_al_frente() -> str:
    if not poderes.EN_WINDOWS:
        return ""
    import ctypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    largo = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(largo + 1)
    user32.GetWindowTextW(hwnd, buf, largo + 1)
    return buf.value


def paso(titulo: str, ahora: float):
    """Una mirada a la ventana del frente. Devuelve lo que Rojo te diría, o None."""
    if ESTADO["modo"] not in ("estudio", "examen"):
        return None
    sitio = distraccion(titulo)
    if not sitio or sitio in ESTADO["permitidos"]:
        ESTADO["distraido"] = None
        return None
    if ESTADO["distraido"] != sitio:
        ESTADO.update(distraido=sitio, distraido_desde=ahora)
        return None
    if ahora - ESTADO["distraido_desde"] < DISTRAIDO_SEG or ahora - ESTADO["ultimo_aviso"] < ENTRE_AVISOS_SEG:
        return None
    ESTADO["ultimo_aviso"] = ahora
    return FRASES[int(ahora // ENTRE_AVISOS_SEG) % len(FRASES)].format(sitio=sitio)


def _vigilar(desde):
    while ESTADO["modo"] in ("estudio", "examen") and ESTADO["desde"] == desde:
        if time.time() - desde > MAX_ESTUDIO_SEG:
            ESTADO["modo"] = None
            break
        try:
            frase = paso(ventana_al_frente(), time.time())
            if frase:
                DECIR(frase)
        except Exception as e:
            print(f"   (Modo estudio: {e})")
        time.sleep(15)


def _activar(modo: str, tema=""):
    ahora = time.time()
    seguia = ESTADO["modo"] in ("estudio", "examen")
    ESTADO.update(modo=modo, tema=tema, distraido=None, ultimo_aviso=0.0)
    if not seguia:
        ESTADO.update(desde=ahora, permitidos=set())
        if poderes.EN_WINDOWS:
            threading.Thread(target=_vigilar, args=(ahora,), daemon=True).start()
    poderes.abrir_url(f"{poderes.SITIO}/focus-flow/")


def estudio(con_musica=False) -> str:
    _activar("estudio")
    texto = "Modo estudio: abrí Focus Flow."
    if con_musica:
        poderes.poner_musica("lofi para estudiar")
        texto += " Y te puse música tranquila."
    return texto + (" Si te vas a YouTube o a redes, te lo recuerdo. Cuando termines, dime «terminé de estudiar»."
                    if poderes.EN_WINDOWS else "")


def _proximo_examen(tema: str):
    hoy = datetime.date.today()
    eventos = poderes.eventos_entre(hoy, 60) or []
    palabras = [p for p in poderes.limpiar(tema).split() if len(p) > 3]
    for fecha, hora, titulo, _ in eventos:
        t = poderes.limpiar(titulo)
        if re.search(r"\b(examen|parcial|final|quiz|evaluacion|osce|recuperatorio|segunda instancia)\b", t) \
                and all(p[:6] in t for p in palabras):
            return fecha, hora, titulo
    return None


def examen(tema: str = "") -> str:
    tema = (tema or "").strip(" .?¡!")
    partes = []
    try:
        proximo = _proximo_examen(tema)
    except Exception:
        proximo = None
    if proximo:
        fecha, hora, titulo = proximo
        dias = (fecha - datetime.date.today()).days
        cuando = "es hoy" if dias == 0 else "es mañana" if dias == 1 else f"es el {poderes.DIAS[fecha.weekday()]} {fecha.day}"
        if hora != "todo el día":
            cuando += f" a las {poderes.hora_hablada(hora)}"
        partes.append(f"Tu «{titulo}» {cuando}" + (f": faltan {dias} días." if dias > 1 else "."))
        if not tema:
            tema = re.sub(r"\b(examen|parcial|final|quiz|evaluacion|osce|recuperatorio|de|del|la|el|1er|2do|primer|"
                          r"segundo|tercer)\b", " ", poderes.limpiar(titulo))
            tema = " ".join(tema.split())
    _activar("examen", tema)
    partes.append("Modo examen: abrí Focus Flow y quedo atento a las distracciones.")
    if tema:
        import estudio as apuntes
        partes.append(apuntes.empezar_quiz(tema, 5))
    else:
        partes.append("¿De qué tema te pregunto? Dime, por ejemplo: hazme 5 preguntas de hematología.")
    return " ".join(partes)


def permitir() -> str:
    sitio = ESTADO.get("distraido") or next((s for p, s in SITIOS if re.search(p, ventana_al_frente().lower())), None)
    if ESTADO["modo"] not in ("estudio", "examen"):
        return "Ok."
    if sitio:
        ESTADO["permitidos"].add(sitio)
        ESTADO["distraido"] = None
        return f"Entendido, {sitio} no cuenta hasta que termines de estudiar."
    return "Entendido."


def _duracion(segundos: float) -> str:
    minutos = round(segundos / 60)
    horas, minutos = divmod(minutos, 60)
    if horas:
        return f"{horas} hora{'s' if horas > 1 else ''}" + (f" y {minutos} minutos" if minutos else "")
    return f"{minutos} minuto{'s' if minutos != 1 else ''}"


def terminar() -> str:
    if ESTADO["modo"] not in ("estudio", "examen"):
        ESTADO["modo"] = None
        return "Listo, estamos en modo normal."
    estuvo = time.time() - ESTADO["desde"]
    ESTADO.update(modo=None, distraido=None)
    return f"Listo, salimos del modo estudio. Estuviste {_duracion(estuvo)} enfocado. ¡Bien hecho!"


# ---------------------------------------------------------------- noche y mañana
def apagar_pantalla():
    if poderes.EN_WINDOWS:
        import ctypes
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)    # a todas: WM_SYSCOMMAND, SC_MONITORPOWER, apagar


def _cosas(eventos) -> str:
    partes = [f"a las {poderes.hora_hablada(h)}, {n}" if h != "todo el día" else f"todo el día, {n}"
              for _, h, n, _ in eventos[:3]]
    mas = f", y {len(eventos) - 3} más" if len(eventos) > 3 else ""
    return "; ".join(partes) + mas


def buenas_noches(ahora=None) -> str:
    quien = poderes.nombre_usuario_corto()
    partes = [f"Buenas noches{', ' + quien if quien else ''}."]
    ahora = ahora or datetime.datetime.now()
    manana = ahora.date() + datetime.timedelta(days=0 if ahora.hour < 5 else 1)   # a la 1 a. m., «mañana» es hoy
    try:
        eventos = poderes.eventos_entre(manana, 1)
    except Exception:
        eventos = None
    if eventos:
        partes.append(f"Mañana tienes {len(eventos)}: {_cosas(eventos)}.")
    elif eventos == []:
        partes.append("Mañana no tienes nada en tu agenda.")
    try:
        lugar, datos = poderes.pronostico_datos(poderes.ciudad())
        d = datos["daily"]
        i = 0 if ahora.hour < 5 else 1
        lluvia = d["precipitation_probability_max"][i] or 0
        partes.append(f"Mañana en {lugar}, entre {round(d['temperature_2m_min'][i])} y "
                      f"{round(d['temperature_2m_max'][i])} grados, "
                      + (f"con {lluvia} por ciento de probabilidad de lluvia." if lluvia >= 30 else "sin lluvia."))
    except Exception:
        pass
    ESTADO.update(modo="noche", desde=time.time(), distraido=None)
    if poderes.ULTIMO.get("aparte"):
        poderes.cerrar_aparte()
        poderes.ULTIMO["titulo"] = None
    partes.append("Apago la pantalla. Que descanses.")
    texto = " ".join(partes)
    threading.Timer(max(6.0, len(texto) / 13), apagar_pantalla).start()     # cuando termine de hablar
    return texto


def callado() -> bool:
    """Después de «buenas noches», Rojo no habla solo (avisos de la agenda) hasta las 6 de la mañana."""
    if ESTADO["modo"] != "noche":
        return False
    desde = datetime.datetime.fromtimestamp(ESTADO["desde"])
    fin = desde.replace(hour=6, minute=0, second=0, microsecond=0)
    if desde.hour >= 6:
        fin += datetime.timedelta(days=1)
    if datetime.datetime.now() >= fin:
        ESTADO["modo"] = None
        return False
    return True


def buenos_dias() -> str:
    ESTADO["modo"] = None if ESTADO["modo"] == "noche" else ESTADO["modo"]
    partes = [poderes.saludo()]
    try:
        eventos = poderes.eventos_entre(datetime.date.today(), 1)
    except Exception:
        eventos = None
    if eventos:
        partes.append(f"Hoy tienes {len(eventos)}: {_cosas(eventos)}.")
    elif eventos == []:
        partes.append("Hoy no tienes nada en tu agenda.")
    return " ".join(partes)


def etiqueta() -> str:
    """Lo que muestra la pantalla de Rojo arriba: «📚 Modo estudio · 25 min», «🌙 Buenas noches»."""
    if ESTADO["modo"] in ("estudio", "examen"):
        minutos = round((time.time() - ESTADO["desde"]) / 60)
        return f"{'📚 Modo estudio' if ESTADO['modo'] == 'estudio' else '📝 Modo examen'} · {minutos} min"
    return "🌙 Buenas noches" if callado() else ""


def usar(cual: str, tema: str = "") -> str:
    """Para el cerebro (Groq o Claude)."""
    cual = poderes.limpiar(cual or "")
    if "examen" in cual:
        return examen(tema)
    if "estudio" in cual:
        return estudio()
    if "noche" in cual or "dormir" in cual:
        return buenas_noches()
    return terminar()


# ---------------------------------------------------------------- frases
def preguntar(t: str):
    """t: la frase limpia (sin tildes). Devuelve la respuesta o None."""
    t = " ".join(t.split())
    sin_nombre = re.sub(r"\brojo\b", " ", t)
    if re.search(r"\b(termine|ya termine|acabe|ya acabe)\s+(de estudiar|el estudio|mi sesion)\b|"
                 r"\b(sal|salir|salgamos|salte|desactiva|apaga|termina|quita|cierra)\s+(del?\s+|el\s+)?modo\s+"
                 r"(estudio|examen)\b|\bmodo normal\b", t):
        return terminar()
    if re.search(r"\b(es para (estudiar|la u|la universidad|el estudio|clases?|la clase)|es de la u|"
                 r"estoy estudiando con (eso|esto|el video))\b", t) and ESTADO["modo"] in ("estudio", "examen"):
        return permitir()
    m = re.search(r"\bmodo examen\b(\s+(de|del|para)\s+(?P<tema>.+))?$", t)
    if m:
        return examen(m.group("tema") or "")
    if (re.search(r"\b(modo estudio|vamos a estudiar|empecemos a estudiar|voy a estudiar|hora de estudiar)\b", t)
            or re.fullmatch(r"\s*(a estudiar|empezar a estudiar|empieza a estudiar)(\s+con musica)?\s*", sin_nombre)) \
            and "focus" not in t:
        return estudio(con_musica=bool(re.search(r"\b(musica|lofi)\b", t)))
    hora = datetime.datetime.now().hour
    if re.search(r"\b(me voy a dormir|me voy a acostar|me voy a la cama|modo (buenas )?noches?|modo dormir|"
                 r"vamos a dormir|hora de dormir)\b", t) or \
            (re.fullmatch(r"\s*(buenas noches)(\s+(entonces|ya|chau|nos vemos))?\s*", sin_nombre)
             and (hora >= 21 or hora < 4)):
        return buenas_noches()
    if re.fullmatch(r"\s*(buen(os|as)? dias|buen dia)(\s+(que tal|como estas))?\s*", sin_nombre):
        return buenos_dias()
    return None
