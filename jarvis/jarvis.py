"""
Jarvis local — todo corre en tu laptop, nada sale a internet.

  Oído:        faster-whisper  (voz -> texto)
  Cerebro:     Ollama          (modelo de IA local)
  Voz:         Piper           (texto -> voz)
  Activación:  openWakeWord    ("Hey Jarvis")

Uso:
  python jarvis.py --texto     # fase 1: chat escrito (solo necesita Ollama)
  python jarvis.py --voz       # fase 2: hablas con Enter, te responde hablando
  python jarvis.py             # fase 3: dices "Hey Jarvis" y te escucha
"""

import os
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")   # avisos inofensivos en Windows
import warnings
warnings.filterwarnings("ignore")
import argparse
import re
import datetime
import json
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

import poderes

# ----------------------------------------------------------------- ajustes
CARPETA = Path(__file__).parent
MODELO_IA = poderes.config().get("modelo_local", "qwen3:8b")          # cámbialo por "llama3.2:3b" si tu laptop va lenta
MODELO_OIDO = poderes.config().get("oido", "small")   # "medium" entiende mejor pero es más lento
VOZ = "es_MX-ald-medium"          # voz de hombre. Otras: "es_ES-davefx-medium" (España, hombre)
VELOCIDAD_VOZ = 0.85              # menos = habla más rápido (1.0 = normal)

# Voz humana (opcional): ElevenLabs. Se activa solo si existe clave_elevenlabs.txt
# (ábrelo con jarvis.bat, opción 5). Con ella, el texto de las respuestas sale a internet.
ARCHIVO_CLAVE = CARPETA / "clave_elevenlabs.txt"
VOCES = [   # (motor, nombre, id, cómo suena). Se elige con jarvis.bat, opción 6
    ("edge", "Alex", "es-PE-AlexNeural", "peruano, natural · GRATIS e ilimitada"),
    ("edge", "Marcelo", "es-BO-MarceloNeural", "boliviano, natural · GRATIS e ilimitada"),
    ("edge", "Jorge", "es-MX-JorgeNeural", "mexicano, cálido · GRATIS e ilimitada"),
    ("edge", "Tomás", "es-AR-TomasNeural", "argentino · GRATIS e ilimitada"),
    ("edge", "Álvaro", "es-ES-AlvaroNeural", "español de España · GRATIS e ilimitada"),
    ("eleven", "Chris", "iP95p4xoKVk53GtNz6dV", "ElevenLabs: natural y relajado · gasta créditos"),
    ("eleven", "Will", "bIHbv24MWmeRgasZH58o", "ElevenLabs: amigable y tranquilo · gasta créditos"),
    ("eleven", "Liam", "TX3LPaxmHKxFdv7VOQHJ", "ElevenLabs: joven y con energía · gasta créditos"),
    ("eleven", "George", "JBFqnCBsd6RMkjVDRZzb", "ElevenLabs: tipo mayordomo · gasta créditos"),
    ("piper", "Robot", VOZ, "la voz local, sin internet"),
]
VELOCIDAD_EDGE = "+8%"        # más = habla más rápido


def voz_elegida():
    """(motor, id). Por defecto: Alex, gratis."""
    c = poderes.config()
    if c.get("motor"):
        return c["motor"], c.get("voz", "")
    return "edge", VOCES[0][2]

MODELO_ELEVEN = "eleven_flash_v2_5"   # el más rápido, habla español
ARCHIVO_MEMORIA = CARPETA / "memoria.json"
SENSIBILIDAD_ACTIVACION = poderes.config().get("sensibilidad", 0.35)   # menos = te oye más fácil
FRECUENCIA = 16000                # Whisper y openWakeWord trabajan a 16 kHz

SITIO = "https://jcoronadoccorimanya08-jpg.github.io"
APPS = {
    "rachas": f"{SITIO}/",
    "val q": f"{SITIO}/val-quirurgico/",
    "bitacora": f"{SITIO}/Bitacora/",
    "billeflash": f"{SITIO}/BilleFlash/",
    "diario": f"{SITIO}/diario/",
    "focus flow": f"{SITIO}/focus-flow/",
}

ASISTENTE = poderes.config().get("asistente", "Rojo")   # su nombre: también es la palabra para despertarlo
PERSONALIDAD = f"""Eres {ASISTENTE}, el asistente personal de tu usuario, que es peruano.
Hablas en español de forma breve, clara y con un toque de humor elegante.
Tus respuestas se leen en voz alta: no uses listas, emojis, asteriscos ni markdown,
y responde en una a tres frases salvo que te pidan más.
Usa las herramientas cuando sirvan; no inventes la hora, la fecha ni lo que recuerdas."""


# ----------------------------------------------------------------- memoria
def leer_memoria():
    try:
        return json.loads(ARCHIVO_MEMORIA.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def guardar_memoria(datos):
    ARCHIVO_MEMORIA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------- herramientas (las "manos")
def ver_hora():
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    ahora = datetime.datetime.now()
    return f"{dias[ahora.weekday()]} {ahora:%d/%m/%Y}, {ahora:%H:%M}"


def abrir_app(nombre: str):
    clave = nombre.lower().replace("á", "a").replace("í", "i").strip()
    for app, url in APPS.items():
        if app in clave or clave in app:
            poderes.abrir_url(url)
            return f"Abrí {app}."
    return f"No conozco esa app. Las que tengo son: {', '.join(APPS)}."


def recordar(dato: str):
    memoria = leer_memoria()
    memoria.append({"fecha": f"{datetime.date.today()}", "dato": dato})
    guardar_memoria(memoria)
    return "Guardado."


def olvidar(dato: str):
    memoria = leer_memoria()
    quedan = [m for m in memoria if dato.lower() not in m["dato"].lower()]
    guardar_memoria(quedan)
    return f"Borré {len(memoria) - len(quedan)} recuerdo(s)."


HERRAMIENTAS = {"ver_hora": ver_hora, "abrir_app": abrir_app, "recordar": recordar, "olvidar": olvidar}

DEFINICIONES = [
    {"type": "function", "function": {
        "name": "ver_hora", "description": "Da el día, la fecha y la hora actuales.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "abrir_app",
        "description": "Abre en el navegador una de las apps del usuario: " + ", ".join(APPS) + ".",
        "parameters": {"type": "object", "required": ["nombre"],
                       "properties": {"nombre": {"type": "string", "description": "Nombre de la app"}}}}},
    {"type": "function", "function": {
        "name": "recordar", "description": "Guarda un dato que el usuario quiere que recuerdes.",
        "parameters": {"type": "object", "required": ["dato"],
                       "properties": {"dato": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "olvidar", "description": "Borra los recuerdos que contengan ese texto.",
        "parameters": {"type": "object", "required": ["dato"],
                       "properties": {"dato": {"type": "string"}}}}},
]


def buscar_noticias(tema: str, cuantas=5):
    """Titulares de Google Noticias. Es lo único que sale a internet, y solo lleva el tema."""
    import urllib.parse
    import xml.etree.ElementTree as ET
    url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(tema)
           + "&hl=es-419&gl=BO&ceid=BO:es-419")
    pedido = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=10) as r:
        items = ET.fromstring(r.read()).findall("./channel/item")[:cuantas]
    return [i.findtext("title", "") for i in items]


def tema_de_noticias(texto: str):
    """'¿Qué noticias hay de Cochabamba?' -> 'Cochabamba'. None si no pide noticias."""
    t = texto.lower()
    if "noticia" not in t:
        return None
    for palabra in (" sobre ", " de ", " del ", " en "):
        if palabra in t:
            tema = texto[t.rindex(palabra) + len(palabra):]
            return tema.strip(" ?¿.!¡,") or "Bolivia"
    return "Bolivia"


def respuesta_directa(texto: str):
    """La hora y la fecha se contestan con el reloj de la laptop: la IA a veces las inventa."""
    t = texto.lower().replace("¿", "").replace("?", "").replace("é", "e").replace("í", "i")
    ahora = datetime.datetime.now()
    if "que hora" in t or "hora es" in t or "dime la hora" in t:
        return f"Son las {ahora:%H:%M}."
    if "que dia" in t or "que fecha" in t or "fecha de hoy" in t:
        return f"Hoy es {ver_hora().rsplit(',', 1)[0]}."
    return None


# ----------------------------------------------------------------- cerebro
class Cerebro:
    def __init__(self):
        import ollama
        self.ollama = ollama
        self.historial = []
        self.nube = None
        import nube
        if nube.leer_clave():
            try:
                self.nube = nube.Nube(PERSONALIDAD, leer_memoria, recordar, olvidar)
            except Exception as e:
                print(f"No pude conectar a Claude ({e}). Uso el cerebro local.")
        import gratis
        if not self.nube and gratis.leer_clave():
            self.nube = gratis.Gratis(PERSONALIDAD, leer_memoria, recordar, olvidar)

    def sistema(self):
        recuerdos = "\n".join(f"- ({m['fecha']}) {m['dato']}" for m in leer_memoria()) or "(nada todavía)"
        return {"role": "system", "content": (
            f"{PERSONALIDAD}\n\nAhora mismo es {ver_hora()} (hora de la laptop del usuario). "
            f"Si te preguntan la hora o la fecha, usa exactamente este dato.\n\n"
            f"Lo que recuerdas del usuario:\n{recuerdos}")}

    def responder(self, texto: str) -> str:
        directa = respuesta_directa(texto)
        if directa:                                     # hora y fecha: sin pasar por la IA
            self.historial += [{"role": "user", "content": texto},
                               {"role": "assistant", "content": directa}]
            return directa
        try:
            hecho = poderes.ejecutar(texto)               # música, agenda, volumen, clima...
        except Exception as e:
            hecho = f"Algo falló al hacerlo: {e}"
        if hecho:
            print(f"   [poder -> {hecho}]")
            self.historial += [{"role": "user", "content": texto},
                               {"role": "assistant", "content": hecho}]
            return hecho
        if self.nube:
            try:
                return self.nube.responder(texto)
            except Exception as e:
                limite = " (se acabó el límite gratis por ahora)" if "429" in str(e) else ""
                print(f"   (La nube no respondió{limite}: {str(e)[:100]}. Uso el cerebro local.)")
                self.nube.mensajes = []
        tema = tema_de_noticias(texto)
        if tema:
            try:
                titulares = buscar_noticias(tema)
            except Exception:
                return "No pude conectarme a las noticias. Revisa tu internet."
            if not titulares:
                return f"No encontré noticias sobre {tema}."
            print("   [noticias: " + " | ".join(titulares) + "]")
            texto = (f"{texto}\n\nTitulares de hoy sobre {tema}:\n- " + "\n- ".join(titulares)
                     + "\n\nResume estos titulares en dos o tres frases, sin inventar nada más.")
        consulta = None if tema else poderes.pide_busqueda(texto)
        if consulta:
            try:
                resultados = poderes.buscar_web(consulta)
            except Exception:
                return "No pude conectarme a internet para buscar eso."
            if not resultados:
                return f"No encontré nada en internet sobre {consulta}."
            print("   [internet: " + " | ".join(r[:60] for r in resultados) + "]")
            texto = (f"{texto}\n\nResultados de internet:\n- " + "\n- ".join(resultados)
                     + "\n\nResponde con lo que dicen estos resultados, en dos o tres frases. "
                       "Si no alcanza, dilo. No inventes.")
        self.historial.append({"role": "user", "content": texto})
        self.historial = self.historial[-20:]          # memoria corta: últimos 20 mensajes
        for _ in range(5):                              # hasta 5 rondas de herramientas
            extra = {"think": False} if MODELO_IA.startswith("qwen3") else {}   # sin "pensar": responde rápido
            r = self.ollama.chat(model=MODELO_IA, messages=[self.sistema(), *self.historial],
                                 tools=DEFINICIONES, keep_alive="30m",
                                 options={"temperature": 0.4, "num_ctx": 8192}, **extra)
            msg = r.message
            self.historial.append(msg)
            if not msg.tool_calls:
                return (msg.content or "").strip()
            for llamada in msg.tool_calls:
                nombre, args = llamada.function.name, llamada.function.arguments or {}
                try:
                    resultado = HERRAMIENTAS[nombre](**args)
                except Exception as e:                  # el modelo pidió algo raro
                    resultado = f"Error: {e}"
                print(f"   [{nombre}{args} -> {resultado}]")
                self.historial.append({"role": "tool", "content": str(resultado), "tool_name": nombre})
        return "Me enredé un poco, ¿me lo repites?"


# ----------------------------------------------------------------- voz
def descargar_voz():
    carpeta = CARPETA / "voces"
    carpeta.mkdir(exist_ok=True)
    idioma, nombre, calidad = VOZ.split("-")
    base = (f"https://huggingface.co/rhasspy/piper-voices/resolve/main/"
            f"{idioma.split('_')[0]}/{idioma}/{nombre}/{calidad}/{VOZ}")
    for ext in (".onnx", ".onnx.json"):
        destino = carpeta / f"{VOZ}{ext}"
        if not destino.exists():
            print(f"Descargando voz {destino.name} (solo la primera vez)...")
            urllib.request.urlretrieve(base + ext, destino)
    return carpeta / f"{VOZ}.onnx"


def leer_clave():
    try:
        return ARCHIVO_CLAVE.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


class Voz:
    """Edge (gratis, natural), ElevenLabs (créditos) o Piper (local). Si una falla, usa Piper."""

    def __init__(self):
        import numpy as np
        import sounddevice as sd
        self.np, self.sd = np, sd
        self.clave = leer_clave()
        self.piper = None
        self.motor, self.id = voz_elegida()
        if self.motor == "eleven" and not self.clave:
            self.motor, self.id = "edge", VOCES[0][2]
        self.nombre = next((v[1] for v in VOCES if v[2] == self.id), "personalizada")
        print(f"Voz: {self.nombre} ({self.motor})")

    def _cargar_piper(self):
        if self.piper is None:
            from piper import PiperVoice
            self.piper = PiperVoice.load(str(descargar_voz()))

    def _edge(self, texto):
        import asyncio
        import edge_tts
        import miniaudio

        async def bajar():
            datos = b""
            async for trozo in edge_tts.Communicate(texto, self.id, rate=VELOCIDAD_EDGE).stream():
                if trozo["type"] == "audio":
                    datos += trozo["data"]
            return datos
        mp3 = asyncio.run(bajar())
        sonido = miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16,
                                  nchannels=1, sample_rate=24000)
        return self.np.array(sonido.samples, dtype=self.np.int16), 24000

    def _eleven(self, texto):
        url = (f"https://api.elevenlabs.io/v1/text-to-speech/{self.id}"
               f"?output_format=pcm_22050")
        cuerpo = json.dumps({"text": texto, "model_id": MODELO_ELEVEN}).encode()
        pedido = urllib.request.Request(url, data=cuerpo, method="POST", headers={
            "xi-api-key": self.clave, "Content-Type": "application/json"})
        with urllib.request.urlopen(pedido, timeout=20) as r:
            return self.np.frombuffer(r.read(), dtype=self.np.int16), 22050

    def _piper(self, texto):
        self._cargar_piper()
        from piper import SynthesisConfig
        trozos = [p.audio_int16_array for p in
                  self.piper.synthesize(texto, SynthesisConfig(length_scale=VELOCIDAD_VOZ))]
        return self.np.concatenate(trozos), self.piper.config.sample_rate

    def decir(self, texto: str):
        if not texto:
            return
        audio = None
        if self.motor in ("edge", "eleven"):
            try:
                audio = self._edge(texto) if self.motor == "edge" else self._eleven(texto)
            except Exception as e:
                aviso = "se acabaron los créditos o " if self.motor == "eleven" else ""
                print(f"   (La voz {self.nombre} falló: {aviso}{str(e)[:80]}. Uso la voz local.)")
        if audio is None:
            audio = self._piper(texto)
        self.sd.play(*audio)
        self.sd.wait()


# ----------------------------------------------------------------- oído
PISTA = "Conversación en español de Bolivia con Rojo, el asistente. Rojo, ¿qué hora es? Pon música, cierra eso, minimiza todo."
VARIANTES_ROJO = {"rojo", "roja", "rojos", "rojito", "rocho", "roho", "rolo", "rojó"}


class Oido:
    """Dos oídos: uno liviano en la laptop (solo para oír "Rojo", al toque) y uno preciso para tus frases:
    Groq (Whisper grande, gratis) si hay clave; si no hay internet, el de la laptop."""

    def __init__(self):
        import numpy as np
        import sounddevice as sd
        from faster_whisper import WhisperModel
        self.np, self.sd = np, sd
        print("Cargando el oído...")
        self.rapido = WhisperModel(poderes.config().get("oido_rapido", "base"), device="cpu", compute_type="int8")
        self._preciso = None

    @property
    def modelo(self):
        if self._preciso is None:                          # solo se carga si Groq no está
            from faster_whisper import WhisperModel
            self._preciso = WhisperModel(MODELO_OIDO, device="cpu", compute_type="int8")
        return self._preciso

    def texto(self, audio, rapido=False):
        """Voz -> texto. rapido=True: el oído liviano (para la palabra "Rojo")."""
        if rapido:
            partes, _ = self.rapido.transcribe(audio, language="es", beam_size=1, vad_filter=True,
                                               initial_prompt="Rojo, ¿qué hora es? Rojo, pon música.")
            return " ".join(p.text for p in partes).strip()
        import gratis
        t0 = time.time()
        dicho = gratis.transcribir(audio, pista=PISTA)
        if dicho is None:
            partes, _ = self.modelo.transcribe(audio, language="es", vad_filter=True, beam_size=1,
                                               initial_prompt=PISTA)
            dicho = " ".join(p.text for p in partes).strip()
        print(f"   (oído: {time.time() - t0:.1f} s)")
        return dicho

    def grabar(self, max_seg=15, silencio_seg=1.2, espera_seg=6):
        """Graba hasta que dejes de hablar ~1 segundo."""
        np = self.np
        bloque = int(FRECUENCIA * 0.1)
        audio, callado, hablo = [], 0, False
        with self.sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32") as mic:
            ruido = max(np.sqrt(np.mean(mic.read(bloque)[0] ** 2)) * 2.5, 0.004)
            for _ in range(int(max_seg / 0.1)):
                trozo = mic.read(bloque)[0][:, 0]
                audio.append(trozo)
                if np.sqrt(np.mean(trozo ** 2)) > ruido:
                    hablo, callado = True, 0
                else:
                    callado += 1
                if hablo and callado * 0.1 > silencio_seg:
                    break
                if not hablo and len(audio) * 0.1 > espera_seg:   # no habló: nada
                    return None
        return np.concatenate(audio)

    def escuchar(self, espera_seg=6):
        audio = self.grabar(espera_seg=espera_seg)
        return "" if audio is None else self.texto(audio)


# ----------------------------------------------------------- activación
class Activacion:
    """Escucha siempre. Cuando alguien habla, el oído liviano revisa solo el comienzo de la frase buscando
    "Rojo" (rápido, sin saturar la laptop). Si lo dijiste, la frase entera la transcribe el oído preciso.
    Así puedes decir todo de corrido: "Rojo, ¿qué hora es?"."""

    def __init__(self, oido):
        import numpy as np
        import sounddevice as sd
        self.np, self.sd, self.oido = np, sd, oido
        nombres = poderes.config().get("palabras_activacion") or [ASISTENTE]
        self.palabras = {poderes.limpiar(n) for n in nombres if n.strip()}
        if "rojo" in self.palabras:
            self.palabras |= VARIANTES_ROJO
        self.ruido = 0.005
        self.sensibilidad = float(poderes.config().get("sensibilidad_voz", 2.5))   # menos = te oye más fácil

    def _frase(self, boton):
        """Graba una frase (desde que empiezas a hablar hasta una pausa). None si tocaron el botón."""
        np = self.np
        bloque = int(FRECUENCIA * 0.1)
        previo, frase, callado = [], [], 0
        with self.sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32") as mic:
            while True:
                if boton is not None and boton.is_set():
                    boton.clear()
                    return None
                trozo = mic.read(bloque)[0][:, 0]
                energia = float(np.sqrt(np.mean(trozo ** 2)))
                umbral = max(self.ruido * self.sensibilidad, 0.003)
                if not frase:
                    if energia > umbral:
                        frase = previo[-4:] + [trozo]          # incluye un poquito antes de que hablaras
                    else:
                        self.ruido = 0.95 * self.ruido + 0.05 * energia   # se adapta al ruido del cuarto
                        previo = (previo + [trozo])[-4:]
                    continue
                frase.append(trozo)
                callado = callado + 1 if energia <= umbral else 0
                if callado >= 6 or len(frase) >= 80:           # 0.6 s de pausa, o 8 s de frase
                    return np.concatenate(frase)

    def _tiene_nombre(self, texto):
        palabras = texto.split()
        for i, palabra in enumerate(palabras[:3]):              # el nombre va al comienzo ("Oye Rojo...")
            if poderes.limpiar(palabra) in self.palabras:
                return i
        return None

    def esperar(self, boton=None):
        """Vuelve cuando oye su nombre (o tocan el núcleo). Devuelve lo que dijiste después del nombre."""
        print(f'\n(Esperando "{ASISTENTE}"... puedes decir: "{ASISTENTE}, ¿qué hora es?")')
        while True:
            audio = self._frase(boton)
            if audio is None:
                return ""
            if len(audio) < FRECUENCIA * 0.3:
                continue
            inicio = audio[: int(FRECUENCIA * 2.5)]             # solo el comienzo: es mucho más rápido
            texto = self.oido.texto(inicio, rapido=True)
            if not texto:
                continue
            print(f"   (oí: {texto})")
            if self._tiene_nombre(texto) is None:
                continue
            if len(audio) <= FRECUENCIA * 1.2:                  # solo dijo "Rojo"
                return ""
            completo = self.oido.texto(audio)                    # la frase entera, con el oído preciso
            print(f"   (frase: {completo})")
            i = self._tiene_nombre(completo)
            resto = " ".join(completo.split()[(i + 1) if i is not None else 0:]).strip(" ,.;:!¡¿?")
            return resto if len(resto) >= 3 else ""


def pitido(sd, np):
    t = np.linspace(0, 0.25, int(44100 * 0.25), False)
    sd.play((np.sin(2 * np.pi * 1000 * t) * 0.6).astype(np.float32), 44100)
    sd.wait()
    print("🎙️  Te escucho... habla ahora")


# ----------------------------------------------------------------- pantalla
ESTADO = {"estado": "cargando", "tu": "", "jarvis": "", "cerebro": "", "voz": ""}


def cambiar(**cambios):
    ESTADO.update(cambios)


def conversar(cerebro, voz, texto):
    """Una vuelta completa: pensar, mostrar y hablar."""
    cambiar(estado="pensando", tu=texto, jarvis="")
    t0 = time.time()
    respuesta = cerebro.responder(texto)
    t1 = time.time()
    print(f"{ASISTENTE} (pensó {t1 - t0:.1f} s):", respuesta)
    cambiar(estado="hablando", jarvis=respuesta)
    voz.decir(respuesta)
    print(f"   (habló en {time.time() - t1:.1f} s)")


PROPIA = "http://127.0.0.1:8765"      # la pantalla de Rojo: la única que puede darle órdenes


def rojo_ya_abierto():
    """¿Ya hay un Rojo prendido? (solo puede haber uno: si no, se pisan con el micrófono)."""
    try:
        with urllib.request.urlopen(PROPIA + "/estado", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def servir_pantalla(cerebro, voz, boton, candado, abrir=True):
    import threading
    import apps
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    html = (CARPETA / "pantalla.html").read_bytes()

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _enviar(self, cuerpo, tipo):
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            if self.path == "/estado":
                self._enviar(json.dumps(ESTADO).encode(), "application/json")
            else:
                self._enviar(html, "text/html; charset=utf-8")

        def do_OPTIONS(self):
            # Chrome pregunta antes si tus apps (en internet) pueden hablar con la laptop.
            self.send_response(204)
            if self.headers.get("Origin") == apps.ORIGEN_APPS and self.path == "/apps":
                self.send_header("Access-Control-Allow-Origin", apps.ORIGEN_APPS)
                self.send_header("Access-Control-Allow-Methods", "POST")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()

        def do_POST(self):
            largo = min(int(self.headers.get("Content-Length", 0)), 200_000)
            cuerpo = self.rfile.read(largo)
            origen = self.headers.get("Origin", "")
            if self.path == "/apps":
                # Solo tus apps (jcoronadoccorimanya08-jpg.github.io) pueden mandar su resumen.
                ok = origen == apps.ORIGEN_APPS and apps.guardar(cuerpo.decode("utf-8", "ignore"))
                if ok:
                    try:
                        nombre_app = apps.NOMBRES.get(json.loads(cuerpo).get("app"), "una app")
                    except Exception:
                        nombre_app = "una app"
                    print(f"   (📱 {nombre_app} le mandó su resumen a {ASISTENTE})")
                else:
                    print(f"   (rechacé datos de {origen or 'un origen desconocido'})")
                self.send_response(204 if ok else 403)
                self.send_header("Access-Control-Allow-Origin", apps.ORIGEN_APPS)
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.end_headers()
                return
            if origen != PROPIA:
                # Una página cualquiera de internet no puede darle órdenes a Rojo.
                self.send_response(403)
                self.end_headers()
                return
            try:
                datos = json.loads(cuerpo or b"{}")
            except json.JSONDecodeError:
                datos = {}
            if self.path == "/hablar":
                boton.set()
            elif self.path == "/apagar":
                cambiar(estado="apagado", jarvis="Hasta luego. Aquí estaré.")
                threading.Timer(0.8, lambda: os._exit(0)).start()
            elif self.path == "/preguntar" and datos.get("texto", "").strip():
                def tarea():
                    with candado:
                        conversar(cerebro, voz, datos["texto"].strip())
                        cambiar(estado="esperando")
                threading.Thread(target=tarea, daemon=True).start()
            self._enviar(b"{}", "application/json")

    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", 8765), Manejador)   # solo tu laptop la ve
    except OSError:
        print("Ya hay otro Rojo abierto (el puerto 8765 está ocupado).")
        return
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    if abrir:
        abrir_ventana(PROPIA)


def abrir_ventana(url):
    """Abre la pantalla como app (sin barra de Chrome). Si no hay Chrome ni Edge, en el navegador."""
    import subprocess
    if os.name == "nt":
        rutas = [os.path.expandvars(r) for r in (
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
            r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe",
            r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
            r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")]
        for ruta in rutas:
            if os.path.exists(ruta):
                subprocess.Popen([ruta, f"--app={url}", "--window-size=560,900"])
                return
    webbrowser.open(url)


# ----------------------------------------------------------------- arranque
def guardar_clave():
    print("Pega tu clave de ElevenLabs (elevenlabs.io > tu perfil > API Keys) y presiona Enter.")
    print("Se guarda solo en esta carpeta, en tu laptop. Déjala vacía para volver a la voz local.")
    clave = input("Clave: ").strip()
    if clave:
        ARCHIVO_CLAVE.write_text(clave, encoding="utf-8")
        print("Guardada. Probando la voz...")
        Voz().decir("Hola. Soy Jarvis, y ahora sueno mucho más humano.")
    elif ARCHIVO_CLAVE.exists():
        ARCHIVO_CLAVE.unlink()
        print("Clave borrada. Jarvis vuelve a la voz local.")


def elegir_voz():
    print("Voces de Jarvis:\n")
    for i, (_, nombre, _, como) in enumerate(VOCES, 1):
        print(f"  {i:>2}. {nombre:<8} {como}")
    print("\n  También puedes pegar el ID de una voz de la biblioteca de ElevenLabs.")
    while True:
        eleccion = input("\nEscribe el número de la voz (o Enter para salir): ").strip()
        if not eleccion:
            return
        if eleccion.isdigit() and 1 <= int(eleccion) <= len(VOCES):
            motor, nombre, id_voz, _ = VOCES[int(eleccion) - 1]
        elif len(eleccion) >= 15:
            motor, nombre, id_voz = "eleven", "tu voz", eleccion
        else:
            print("Ese número no está en la lista.")
            continue
        if motor == "eleven" and not leer_clave():
            print("Esa voz necesita tu clave de ElevenLabs (opción 5).")
            continue
        poderes.guardar_config(motor=motor, voz=id_voz)
        Voz().decir(f"Hola, soy {nombre}. ¿Qué tal, brother? ¿Te gusta cómo sueno?")
        if input("¿Te quedas con esta voz? (s/n): ").strip().lower().startswith("s"):
            print(f"Listo. Jarvis ahora habla con la voz de {nombre}.")
            return


def configurar_inicio():
    actual = poderes.nombre()
    print("¿Cómo quieres que te llame Jarvis? (ej.: señor Coronado, doctor, Valentín)")
    nuevo = input(f"Nombre [{actual or 'sin nombre'}]: ").strip()
    if nuevo:
        poderes.guardar_config(nombre=nuevo)
    asistente = input(f"¿Cómo se llama tu asistente? Es la palabra para despertarlo [{ASISTENTE}]: ").strip()
    if asistente:
        poderes.guardar_config(asistente=asistente, palabras_activacion=[asistente])
    lugar = input(f"¿De qué ciudad quieres el clima? [{poderes.ciudad()}]: ").strip()
    if lugar:
        poderes.guardar_config(ciudad=lugar)
    if input("¿Quieres que Jarvis se encienda solo al prender la laptop? (s/n): ").strip().lower().startswith("s"):
        ok = poderes.acceso_inicio(True)
        print("Listo: Jarvis se va a encender solo y te va a saludar." if ok else "No pude activarlo.")
    else:
        poderes.acceso_inicio(False)
        print("Listo: Jarvis no se enciende solo.")
    print("\nAsí te va a saludar:\n  " + poderes.saludo())


def conectar_calendario():
    print("Para que Jarvis lea tu Google Calendar:")
    print("  1. Abre calendar.google.com en la laptop.")
    print("  2. Engranaje > Configuración > a la izquierda, en tu calendario, clic en tu nombre.")
    print("  3. Baja hasta 'Dirección secreta en formato iCal' y cópiala.")
    print("  (Es privada: queda solo en esta carpeta. No se la pases a nadie.)\n")
    url = input("Pega la dirección aquí: ").strip()
    if not url.startswith("https://"):
        print("Eso no parece la dirección. Debe empezar con https://calendar.google.com/...")
        return
    poderes.guardar_config(calendario=url)
    print("Probando...")
    print(poderes.leer_agenda("hoy"))


def main():
    import threading
    p = argparse.ArgumentParser(description="Jarvis local")
    p.add_argument("--texto", action="store_true", help="chat escrito, sin micrófono")
    p.add_argument("--voz", action="store_true", help="hablas tras presionar Enter")
    p.add_argument("--pantalla", action="store_true", help="modo Jarvis con pantalla")
    p.add_argument("--clave", action="store_true", help="guardar la clave de ElevenLabs")
    p.add_argument("--voces", action="store_true", help="escuchar y elegir la voz")
    p.add_argument("--calendario", action="store_true", help="conectar Google Calendar")
    p.add_argument("--inicio", action="store_true", help="nombre, ciudad y encender con Windows")
    p.add_argument("--claude", action="store_true", help="conectar Claude como cerebro en la nube")
    p.add_argument("--groq", action="store_true", help="conectar Groq, cerebro gratis en la nube")
    modo = p.parse_args()

    if modo.clave:
        return guardar_clave()
    if modo.voces:
        return elegir_voz()
    if modo.calendario:
        return conectar_calendario()
    if modo.inicio:
        return configurar_inicio()
    if modo.claude:
        import nube
        return nube.guardar_clave()
    if modo.groq:
        import gratis
        return gratis.guardar_clave()

    global MODELO_IA
    if not modo.texto and rojo_ya_abierto():
        print(f"{ASISTENTE} ya está prendido. Te muestro su pantalla.")
        abrir_ventana(PROPIA)
        return
    cerebro = Cerebro()
    for intento in range(40):                 # al prender la laptop, Ollama tarda en arrancar
        try:
            instalados = [m.model for m in cerebro.ollama.list().models]
            break
        except Exception:
            if intento == 0:
                print("Esperando a que arranque Ollama...")
            time.sleep(3)
    else:
        sys.exit("No encuentro Ollama. Ábrelo (la llamita junto a la hora) y vuelve a intentar.")
    if MODELO_IA not in instalados:
        preferidos = ["qwen3:8b", "qwen2.5:7b", "qwen3:4b", "qwen2.5:3b", "llama3.2:3b", "qwen2.5:1.5b"]
        elegido = next((m for m in preferidos if m in instalados), instalados[0] if instalados else None)
        if not elegido:
            sys.exit(f"No hay ningún cerebro descargado. Corre:  ollama pull {MODELO_IA}")
        MODELO_IA = elegido
    import gratis
    if isinstance(cerebro.nube, gratis.Gratis):
        MODELO_IA_VISIBLE = f"Groq {gratis.modelo().split('/')[-1]}"
    elif cerebro.nube:
        import nube
        MODELO_IA_VISIBLE = {"claude-opus-5-5": "Claude Opus 5.5", "claude-haiku-5-5": "Claude Haiku 5.5"}.get(
            nube.modelo(), nube.modelo())
    else:
        MODELO_IA_VISIBLE = MODELO_IA
    print(f"Cerebro: {MODELO_IA_VISIBLE}   |   Reloj de la laptop: {ver_hora()}   |   Versión 21")

    if modo.texto:
        poderes.AVISAR = lambda aviso: print(f"\n\a⏰ Jarvis: {aviso}\nTú: ", end="")
        print("Jarvis listo (modo texto). Escribe 'salir' para terminar.")
        while (texto := input("\nTú: ").strip()).lower() not in ("salir", "exit"):
            if texto:
                print("Jarvis:", cerebro.responder(texto))
        return

    boton, candado = threading.Event(), threading.Lock()
    if modo.pantalla:
        cambiar(cerebro=MODELO_IA_VISIBLE, nombre=ASISTENTE)
        print("Abriendo la pantalla de Jarvis en tu navegador...")
    voz = Voz()
    cambiar(voz=voz.nombre)
    # El servidor corre siempre (para que tus apps le manden su resumen); la ventana, solo en modo pantalla.
    cambiar(nombre=ASISTENTE)
    servir_pantalla(cerebro, voz, boton, candado, abrir=modo.pantalla)

    def avisar(aviso):                               # recordatorios que vencen
        print(f"\n⏰ {aviso}")
        with candado:
            cambiar(estado="hablando", tu="⏰ Recordatorio", jarvis=aviso)
            voz.decir(aviso)
            voz.decir(aviso)
            cambiar(estado="esperando")
    poderes.AVISAR = avisar
    threading.Thread(target=poderes.vigilar_agenda, daemon=True).start()   # avisos antes de cada evento
    threading.Thread(target=poderes.renovar_accesos, daemon=True).start()  # sin «¿Ejecutar?» al prender
    oido = Oido()
    activacion = None if modo.voz else Activacion(oido)
    import numpy as np
    import sounddevice as sd
    bienvenida = poderes.saludo()
    print("Jarvis:", bienvenida)
    cambiar(estado="hablando", jarvis=bienvenida)
    voz.decir(bienvenida)

    while True:
        try:
            cambiar(estado="esperando")
            resto = ""
            if activacion:
                resto = activacion.esperar(boton)
            else:
                input("\n[Enter para hablar, Ctrl+C para salir] ")
            with candado:
                if resto:                                    # "Rojo, ¿qué hora es?": ya tenemos la pregunta
                    texto = resto
                else:
                    pitido(sd, np)
                    cambiar(estado="escuchando", tu="", jarvis="")
                    texto = oido.escuchar()
                if not texto:
                    print("(No te escuché. Intenta otra vez, más cerca del micrófono.)")
                    cambiar(jarvis="No te escuché bien. Inténtalo otra vez.")
                    continue
                # Conversación seguida: después de responder, sigue escuchando unos segundos
                # sin que digas "Hey Jarvis" otra vez. Si te quedas callado, vuelve a esperar.
                while texto:
                    print("Tú:", texto)
                    if any(x in poderes.limpiar(texto) for x in ("apagate", f"descansa {poderes.limpiar(ASISTENTE)}")):
                        cambiar(estado="apagado", tu=texto, jarvis="Hasta luego. Aquí estaré.")
                        voz.decir("Hasta luego. Aquí estaré.")
                        return
                    if any(x in poderes.limpiar(texto) for x in ("gracias", "eso es todo", "nada mas", "listo jarvis")):
                        cambiar(estado="hablando", tu=texto, jarvis="Cuando quieras.")
                        voz.decir("Cuando quieras.")
                        break
                    conversar(cerebro, voz, texto)
                    cambiar(estado="escuchando")
                    print("🎙️  ¿Algo más? (te escucho unos segundos)")
                    texto = oido.escuchar(espera_seg=poderes.config().get("seguir_escuchando", 5))
        except KeyboardInterrupt:
            print("\nHasta luego.")
            return


if __name__ == "__main__":
    main()
