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
try:
    VERSION = (CARPETA / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    VERSION = "?"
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
Usa las herramientas cuando sirvan; no inventes la hora, la fecha ni lo que recuerdas.
Si te preguntan qué puedes hacer, menciona solo lo que tus herramientas permiten.
Agenda y Gmail: con el puente de Google puedes crear, mover y borrar eventos y leer Gmail (solo leer: nunca mandar
ni borrar correos). Para mover o borrar usa mover_evento o borrar_evento: te devuelven una pregunta; léela tal cual
y espera a que el usuario diga que sí. Si una herramienta dice que falta el puente, díselo (jarvis.bat, opción 15).
Modos: estudio, examen y buenas noches (herramienta modo). Puedes mirar la pantalla con ver_pantalla, pero SOLO
si el usuario te lo pide. Puedes buscar archivos por su nombre y abrirlos (buscar_archivos, abrir_archivo).
No puedes leer mensajes de WhatsApp ni leer PDFs escaneados (fotos de páginas). Sí puedes escribir en Word, crear
documentos y tablas de Excel. Nunca envíes un WhatsApp sin que el usuario lo confirme. Para preguntas sobre sus
apuntes, usa la herramienta mis_apuntes."""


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
        self.local_listo = False                      # Ollama: respaldo cuando no hay internet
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
        import estudio
        if estudio.QUIZ["activo"]:                      # examen oral en marcha: lo que dices es tu respuesta
            try:
                return estudio.responder_quiz(texto)
            except Exception as e:
                estudio.QUIZ["activo"] = False
                return f"Se me cortó el examen ({str(e)[:60]}). Pídemelo otra vez cuando quieras."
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
        if not self.local_listo:
            return ("No me pude conectar a mi cerebro en la nube, y el de la laptop todavía no está listo. "
                    "Revisa el internet y vuelve a preguntarme.")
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
        import threading
        import numpy as np
        import sounddevice as sd
        self.np, self.sd = np, sd
        self.parar = threading.Event()               # tocar el núcleo mientras habla: se calla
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

    def _sintetizar(self, texto):
        """Texto -> (audio, frecuencia). Si la voz de internet falla, la de la laptop."""
        if self.motor in ("edge", "eleven"):
            try:
                return self._edge(texto) if self.motor == "edge" else self._eleven(texto)
            except Exception as e:
                aviso = "se acabaron los créditos o " if self.motor == "eleven" else ""
                print(f"   (La voz {self.nombre} falló: {aviso}{str(e)[:80]}. Uso la voz local.)")
        return self._piper(texto)

    def decir(self, texto: str):
        """Habla frase por frase: mientras suena una, ya prepara la siguiente (así empieza a hablar antes)."""
        partes = trocear(texto)
        if not partes:
            return
        if not hasattr(self, "parar"):
            import threading
            self.parar = threading.Event()
        self.parar.clear()
        from concurrent.futures import ThreadPoolExecutor
        try:
            with ThreadPoolExecutor(max_workers=1) as fondo:
                siguiente = fondo.submit(self._sintetizar, partes[0])
                for i in range(len(partes)):
                    audio = siguiente.result()
                    if self.parar.is_set():
                        return
                    if i + 1 < len(partes):
                        siguiente = fondo.submit(self._sintetizar, partes[i + 1])
                    self.sd.play(*audio)
                    self._esperar_audio(len(audio[0]) / audio[1])
        except Exception as e:
            print(f"   (No pude hablar por el parlante: {str(e)[:80]})")


    def _esperar_audio(self, segundos=60.0):
        """Como sd.wait(), pero si tocan el núcleo corta en seco (y nunca espera más de lo que dura el audio)."""
        try:
            stream = self.sd.get_stream()
        except Exception:
            self.sd.wait()
            return
        limite = time.time() + segundos + 2
        while getattr(stream, "active", False) and time.time() < limite:
            if self.parar.is_set():
                self.sd.stop()
                return
            time.sleep(0.05)

    def callar(self):
        self.parar.set()


def trocear(texto: str, largo=220):
    """Parte la respuesta en frases para empezar a hablar al toque (las muy cortas van juntas)."""
    frases = re.split(r"(?<=[.!?;:])\s+", (texto or "").strip())
    partes, actual = [], ""
    for frase in frases:
        if not frase:
            continue
        if actual and len(actual) + len(frase) + 1 > largo:
            partes.append(actual)
            actual = frase
        elif not actual and len(frase) < 40:
            actual = frase
        else:
            actual = f"{actual} {frase}".strip()
        if len(actual) >= 40 and not partes:              # la primera sale apenas tiene sentido
            partes.append(actual)
            actual = ""
    if actual:
        partes.append(actual)
    return partes


# ----------------------------------------------------------------- oído
PISTA = ("Conversación en español de Bolivia con Rojo, el asistente. Rojo, ¿qué hora es? Pon música, stop, "
         "para la música, pausa, cierra eso, cierra la pestaña, minimiza todo.")
VARIANTES_ROJO = {"rojo", "roja", "rojos", "rojito", "rocho", "roho", "rolo", "rojó"}


def microfono():
    """El micrófono elegido en jarvis.bat (opción 12), o None para el de Windows por defecto."""
    nombre = poderes.config().get("microfono")
    if not nombre:
        return None
    try:
        import sounddevice as sd
        for i, d in enumerate(sd.query_devices()):
            if d["name"] == nombre and d["max_input_channels"] > 0:
                return i
    except Exception:
        pass
    return None


def nivel(energia, umbral):
    """Para el medidor de la pantalla: 0 a 100 (50 = justo en el límite para que te oiga)."""
    cambiar(nivel=int(min(100, 50 * energia / max(umbral, 1e-6))))


RUIDO_INVENTADO = ("gracias por ver", "suscribete", "subtitulos", "amara org", "gracias por su atencion",
                   "nos vemos en el proximo", "dale like", "activa la campanita")


def es_ruido(texto: str) -> bool:
    """Whisper a veces «oye» frases que nadie dijo cuando solo hay ruido o música: «[Música]»,
    «♪», «¡Gracias por ver el video!»..."""
    crudo = texto.strip()
    if not crudo or crudo[0] in "[(♪*" or "♪" in crudo:
        return True
    t = poderes.limpiar(crudo)
    if len(t) < 2:
        return True
    return any(f in t for f in RUIDO_INVENTADO)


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
        sensibilidad = float(poderes.config().get("sensibilidad_voz", 2.5))
        with self.sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32", device=microfono()) as mic:
            inicio = [mic.read(bloque)[0][:, 0] for _ in range(3)]
            audio.extend(inicio)
            # El ruido del cuarto: el más bajo de los 3 primeros trozos (así no cuenta el eco de la voz de Rojo)
            ruido = max(min(float(np.sqrt(np.mean(b ** 2))) for b in inicio) * sensibilidad, 0.003)
            for _ in range(int(max_seg / 0.1)):
                trozo = mic.read(bloque)[0][:, 0]
                audio.append(trozo)
                energia = float(np.sqrt(np.mean(trozo ** 2)))
                nivel(energia, ruido)
                if energia > ruido:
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
        if audio is None:
            return ""
        dicho = self.texto(audio)
        if dicho and es_ruido(dicho):
            print(f"   (ignoré ruido: {dicho})")
            return ""
        return dicho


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
        with self.sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32", device=microfono()) as mic:
            while True:
                if boton is not None and boton.is_set():
                    boton.clear()
                    return None
                trozo = mic.read(bloque)[0][:, 0]
                energia = float(np.sqrt(np.mean(trozo ** 2)))
                umbral = max(self.ruido * self.sensibilidad, 0.003)
                nivel(energia, umbral)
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
            if not texto or self._tiene_nombre(texto) is None:
                # No era para Rojo (música, la tele, gente hablando): se acostumbra a ese ruido para no
                # despertarse a cada rato. Cuando vuelve el silencio, se baja solo.
                self.ruido = nuevo_ruido(self.ruido, audio, self.sensibilidad, self.np)
                if texto:
                    print(f"   (oí: {texto})")
                    cambiar(oido=texto)
                continue
            print(f"   (oí: {texto})")
            cambiar(oido=texto)
            if len(audio) <= FRECUENCIA * 1.2:                  # solo dijo "Rojo"
                return ""
            completo = self.oido.texto(audio)                    # la frase entera, con el oído preciso
            print(f"   (frase: {completo})")
            i = self._tiene_nombre(completo)
            resto = " ".join(completo.split()[(i + 1) if i is not None else 0:]).strip(" ,.;:!¡¿?")
            return resto if len(resto) >= 3 else ""


def nuevo_ruido(ruido, audio, sensibilidad, np, tope=0.08):
    """Si sonó algo largo que no era para Rojo, el umbral sube justo por encima de ese ruido (sin pasar el tope)."""
    bloque = int(FRECUENCIA * 0.1)
    n = len(audio) // bloque
    if n < 3:
        return ruido
    energias = np.sqrt(np.mean(np.asarray(audio[: n * bloque]).reshape(n, bloque) ** 2, axis=1))
    return min(max(ruido, 1.1 * float(np.median(energias)) / max(sensibilidad, 0.1)), tope)


def pitido(sd, np):
    t = np.linspace(0, 0.25, int(44100 * 0.25), False)
    sd.play((np.sin(2 * np.pi * 1000 * t) * 0.6).astype(np.float32), 44100)
    sd.wait()
    print("🎙️  Te escucho... habla ahora")


# ----------------------------------------------------------------- pantalla
ESTADO = {"estado": "cargando", "tu": "", "jarvis": "", "cerebro": "", "voz": "", "nivel": 0, "oido": "",
          "version": VERSION}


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
    cache_apps = {"cuando": 0.0, "lista": []}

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
                if time.time() - cache_apps["cuando"] > 5:      # el archivo se lee cada 5 s, no a cada rato
                    cache_apps.update(cuando=time.time(), lista=apps.conectadas())
                import modos
                self._enviar(json.dumps({**ESTADO, "apps": cache_apps["lista"], "modo": modos.etiqueta()}).encode(),
                             "application/json")
            else:
                self._enviar(html, "text/html; charset=utf-8")

        def do_OPTIONS(self):
            # Chrome pregunta antes si tus apps (en internet) pueden hablar con la laptop.
            self.send_response(204)
            if self.headers.get("Origin") == apps.ORIGEN_APPS and self.path in ("/apps", "/hola"):
                self.send_header("Access-Control-Allow-Origin", apps.ORIGEN_APPS)
                self.send_header("Access-Control-Allow-Methods", "POST")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.end_headers()

        def do_POST(self):
            largo = min(int(self.headers.get("Content-Length", 0)), 200_000)
            cuerpo = self.rfile.read(largo)
            origen = self.headers.get("Origin", "")
            if self.path == "/hola":
                # La página «Conectar con Rojo»: confirma que Chrome ya deja a tus apps hablar con Rojo.
                ok = origen == apps.ORIGEN_APPS
                if ok and not ESTADO.get("permiso_apps"):
                    print(f"   (✅ Chrome ya deja que tus apps le hablen a {ASISTENTE})")
                    cambiar(permiso_apps=True)
                self.send_response(204 if ok else 403)
                self.send_header("Access-Control-Allow-Origin", apps.ORIGEN_APPS)
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.end_headers()
                return
            if self.path == "/apps":
                # Solo tus apps (jcoronadoccorimanya08-jpg.github.io) pueden mandar su resumen.
                ok = origen == apps.ORIGEN_APPS and apps.guardar(cuerpo.decode("utf-8", "ignore"))
                if ok == "nuevo":
                    try:
                        nombre_app = apps.NOMBRES.get(json.loads(cuerpo).get("app"), "una app")
                    except Exception:
                        nombre_app = "una app"
                    print(f"   (📱 {nombre_app} le mandó su resumen a {ASISTENTE})")
                elif not ok:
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
                if ESTADO.get("estado") == "hablando":
                    voz.callar()
                else:
                    boton.set()
            elif self.path == "/conectar":
                cambiar(jarvis=poderes.conectar_apps())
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
        Voz().decir("Hola. Soy Rojo, y ahora sueno mucho más humano.")
        import puente
        if puente.conectado():
            print(puente.actualizar_claves().replace("la clave nueva", "esta voz"))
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
    print("¿Cómo quieres que te llame Jarvis? (ej.: señor, doctor, jefe)")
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


def probar_microfono():
    """Elige el micrófono, mide el ruido de tu cuarto y tu voz, y deja a Rojo calibrado."""
    import numpy as np
    import sounddevice as sd
    por_defecto = sd.query_devices(kind="input")
    api = por_defecto["hostapi"]
    entradas = [(i, d) for i, d in enumerate(sd.query_devices())
                if d["max_input_channels"] > 0 and d["hostapi"] == api]
    print("Micrófonos de tu laptop:\n")
    for n, (i, d) in enumerate(entradas, 1):
        marca = "  <- el de Windows" if d["name"] == por_defecto["name"] else ""
        print(f"  {n}. {d['name']}{marca}")
    eleccion = input("\nNúmero del micrófono (Enter = el de Windows): ").strip()
    elegido = entradas[int(eleccion) - 1][1]["name"] if eleccion.isdigit() and 1 <= int(eleccion) <= len(entradas) \
        else por_defecto["name"]
    indice = next(i for i, d in entradas if d["name"] == elegido)

    def medir(segundos):
        audio = sd.rec(int(segundos * FRECUENCIA), samplerate=FRECUENCIA, channels=1, dtype="float32", device=indice)
        sd.wait()
        audio = audio[:, 0]
        bloques = audio[: len(audio) // 1600 * 1600].reshape(-1, 1600)
        return audio, np.sqrt((bloques ** 2).mean(axis=1))

    input("\n1) Quédate en silencio 2 segundos. Presiona Enter y no hables...")
    _, silencio = medir(2)
    input("2) Ahora presiona Enter y di, normal: «Rojo, ¿qué hora es?»...")
    voz_audio, habla = medir(4)
    ruido, voz_nivel = float(np.median(silencio)), float(np.percentile(habla, 90))
    barra = lambda x: "█" * int(min(40, x * 400))
    print(f"\n   Ruido del cuarto: {barra(ruido)} ({ruido:.4f})")
    print(f"   Tu voz:           {barra(voz_nivel)} ({voz_nivel:.4f})")
    if voz_nivel < 0.004:
        print("\n   ⚠️  Casi no te escucho. Revisa: Configuración > Privacidad > Micrófono (permitir apps de escritorio),")
        print("      que el micrófono no esté silenciado, o elige otro número de la lista.")
    sensibilidad = round(min(4.0, max(1.5, (voz_nivel / max(ruido, 1e-4)) / 3)), 2)
    import gratis
    dicho = gratis.transcribir(voz_audio, pista=PISTA)
    if dicho is None:
        from faster_whisper import WhisperModel
        partes, _ = WhisperModel("base", device="cpu", compute_type="int8").transcribe(voz_audio, language="es")
        dicho = " ".join(p.text for p in partes).strip()
    print(f"\n   Entendí: «{dicho}»")
    poderes.guardar_config(microfono=None if elegido == por_defecto["name"] else elegido,
                           sensibilidad_voz=sensibilidad)
    print(f"\nListo: guardé este micrófono y la sensibilidad ({sensibilidad}). Abre Rojo y pruébalo.")


def manejar_contactos():
    """Contactos de WhatsApp: se guardan solo en config.json, en tu laptop."""
    while True:
        todos = poderes.contactos()
        print("\nContactos de WhatsApp de Rojo:")
        for clave, c in sorted(todos.items()):
            print(f"  - {c['nombre']}: {c['numero']}")
        if not todos:
            print("  (ninguno todavía)")
        print(f"\nWhatsApp que usas: {'de escritorio' if poderes.config().get('whatsapp', 'app') == 'app' else 'WhatsApp Web'}")
        print("\n  1. Agregar o cambiar un contacto\n  2. Borrar un contacto\n  3. Cambiar: WhatsApp de escritorio / Web\n  Enter. Salir")
        op = input("\nElige: ").strip()
        if op == "1":
            nombre = input("Nombre (como se lo dirás a Rojo, ej.: mamá, Juan, el doc): ").strip()
            numero = input("Número (ej.: 71234567 o +51987654321): ").strip()
            print(poderes.guardar_contacto(nombre, numero))
        elif op == "2":
            clave = poderes.nombre_contacto(input("¿A quién borro?: "))
            if clave in todos:
                todos.pop(clave)
                poderes.guardar_config(contactos=todos)
                print("Borrado.")
            else:
                print("No lo encontré.")
        elif op == "3":
            nuevo = "web" if poderes.config().get("whatsapp", "app") == "app" else "app"
            poderes.guardar_config(whatsapp=nuevo)
            print("Listo: ahora uso " + ("WhatsApp Web (en Chrome)." if nuevo == "web" else "WhatsApp de escritorio."))
        else:
            return


def manejar_estudio():
    """Las carpetas donde Rojo busca tus apuntes (PDF, .txt, .md)."""
    import estudio
    while True:
        print("\nCarpetas de estudio de Rojo:")
        for c in estudio.carpetas():
            print(f"  - {c}{'' if c.exists() else '  (todavía no existe)'}")
        print("\n  1. Agregar una carpeta (ej.: la de tus PDFs de la U)\n  2. Quitar una carpeta\n"
              "  3. Leer mis apuntes ahora (y ver qué encontró)\n  4. Abrir la carpeta de estudio\n  Enter. Salir")
        op = input("\nElige: ").strip()
        actuales = [str(c) for c in estudio.carpetas()] if poderes.config().get("carpetas_estudio") else []
        if op == "1":
            print("Tip: en el Explorador, clic derecho en la carpeta > «Copiar como ruta», y pégala aquí.")
            ruta = input("Carpeta: ").strip().strip('"')
            if ruta and Path(ruta).is_dir():
                poderes.guardar_config(carpetas_estudio=actuales + [ruta])
                print("Agregada.")
            else:
                print("Esa carpeta no existe. Revisa la ruta.")
        elif op == "2":
            ruta = input("Pega la carpeta a quitar: ").strip().strip('"')
            poderes.guardar_config(carpetas_estudio=[c for c in actuales if c != ruta])
            print("Listo.")
        elif op == "3":
            estudio.indice()
            print(estudio.listar())
        elif op == "4":
            print(estudio.abrir_carpeta())
        else:
            return


def conectar_puente():
    """El puente de Google: se pega una vez en tu cuenta (script.google.com) y Rojo se conecta solo."""
    import subprocess
    import puente
    codigo = puente.CARPETA_CODIGO
    if puente.conectado():
        try:
            version = int(puente.llamar("hola").get("version") or 0)
        except Exception as e:
            version = None
            print(f"Tu puente está guardado, pero no responde: {str(e)[:100]}\n")
        if version is not None and version >= puente.VERSION_ESPERADA:
            print(f"Tu puente de Google ya está conectado y al día (versión {version}).")
            print(puente.actualizar_claves())
            return
        if version is not None:
            return _actualizar_puente(version)
    print("Si YA implementaste el puente, pega aquí su URL (termina en /exec).")
    url = input("Si todavía no, solo aprieta Enter y te abro script.google.com: ").strip()
    if url:
        return _probar_puente(url)
    if os.name == "nt":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-Content -Raw -Encoding UTF8 '{codigo}' | Set-Clipboard"], capture_output=True)
        poderes.abrir_url("https://script.new")
        print("Ya copié el código del puente y te abrí script.google.com con un proyecto nuevo.\n")
    else:
        print(f"Copia el código de {codigo} y abre https://script.new\n")
    print("  1. En el proyecto nuevo: borra todo (Ctrl + A) y pega (Ctrl + V).")
    print("  2. Guarda (Ctrl + S). De nombre ponle: Puente de Rojo.")
    print("  3. Arriba a la derecha: Implementar > Nueva implementación > engranaje > Aplicación web.")
    print("     Ejecutar como: Yo.   Quién tiene acceso: Cualquier usuario.   > Implementar.")
    print("  4. Google pide permisos: Autorizar acceso > tu cuenta > «Google no verificó esta app» >")
    print("     Configuración avanzada > Ir a Puente de Rojo > Permitir. (Es tu propio programa, en tu cuenta.)")
    print("  5. Copia la «URL de la aplicación web» (termina en /exec).\n")
    _probar_puente(input("Pega aquí la URL: ").strip())


def _actualizar_puente(version):
    """El puente ya está conectado pero es de antes: se pega el código nuevo en EL MISMO proyecto."""
    import subprocess
    import puente
    if os.name == "nt":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-Content -Raw -Encoding UTF8 '{puente.CARPETA_CODIGO}' | Set-Clipboard"], capture_output=True)
        poderes.abrir_url("https://script.google.com/home")
    print(f"Tu puente tiene la versión {version} y hace falta la {puente.VERSION_ESPERADA}. Ya copié el código nuevo.\n")
    print("  1. En script.google.com abre TU proyecto del puente (el que ya funciona; no hagas uno nuevo).")
    print("  2. Clic en Código.gs: Ctrl + A, Supr, Ctrl + V. La línea 1 debe empezar con /** . Guarda: Ctrl + S.")
    print("  3. Implementar > Administrar implementaciones > lápiz > Versión: Nueva versión > Implementar.")
    print("     Si Google pide permisos: Autorizar acceso > tu cuenta > Configuración avanzada > Ir a Puente de Rojo")
    print("     > Seleccionar todo > Permitir. La dirección NO cambia: tu celular sigue conectado.\n")
    for _ in range(5):
        if input("Cuando termines, aprieta Enter (o escribe «salir»): ").strip().lower() == "salir":
            return
        try:
            nueva = int(puente.llamar("hola").get("version") or 0)
        except Exception as e:
            print(f"El puente no responde: {str(e)[:100]}")
            continue
        if nueva >= puente.VERSION_ESPERADA:
            print(f"¡Listo! Tu puente ya tiene la versión {nueva}. {puente.actualizar_claves()}")
            return
        print(f"Todavía responde la versión {nueva}: revisa que hiciste «Nueva versión» al implementar.")


def _probar_puente(url):
    """Intenta conectar; si falla, explica qué corregir y deja volver a intentar sin abrir otro proyecto."""
    import puente
    for intento in range(5):
        resultado = puente.conectar(url)
        print("\n" + resultado)
        if resultado.startswith("¡Listo!"):
            print("\nPara tener a Rojo en tu celular: jarvis.bat, opción 16 (o dile «Rojo, conecta mi celular»).")
            return
        otra = input("\nCuando lo corrijas, aprieta Enter para probar otra vez (o pega otra URL; escribe «salir» para "
                     "terminar): ").strip()
        if otra.lower() == "salir":
            return
        url = otra or url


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


def preparar_local(cerebro, intentos=40):
    """Busca el cerebro de la laptop (Ollama). Al prender la laptop tarda un poco en arrancar."""
    global MODELO_IA
    for intento in range(intentos):
        try:
            instalados = [m.model for m in cerebro.ollama.list().models]
            break
        except Exception:
            if intento == 0 and not cerebro.nube:
                print("Esperando a que arranque Ollama...")
            time.sleep(3)
    else:
        return False
    if MODELO_IA not in instalados:
        preferidos = ["qwen3:8b", "qwen2.5:7b", "qwen3:4b", "qwen2.5:3b", "llama3.2:3b", "qwen2.5:1.5b"]
        elegido = next((m for m in preferidos if m in instalados), instalados[0] if instalados else None)
        if not elegido:
            return False
        MODELO_IA = elegido
    cerebro.local_listo = True
    return True


class Registro:
    """Escribe en la ventana negra y, a la vez, en rojo.log (solo en tu laptop; no se sube)."""

    def __init__(self, original, archivo):
        self.original, self.archivo = original, archivo

    def write(self, texto):
        try:
            self.original.write(texto)
        except Exception:
            pass
        try:
            self.archivo.write(texto)
            self.archivo.flush()
        except Exception:
            pass

    def flush(self):
        try:
            self.original.flush()
        except Exception:
            pass


def registrar():
    ruta = CARPETA / "rojo.log"
    try:
        if ruta.exists() and ruta.stat().st_size > 1_000_000:       # que no crezca para siempre
            ruta.replace(CARPETA / "rojo.anterior.log")
        archivo = open(ruta, "a", encoding="utf-8")
    except OSError:
        return
    archivo.write(f"\n===== {datetime.datetime.now():%d/%m/%Y %H:%M} · Versión {VERSION} =====\n")
    sys.stdout = Registro(sys.stdout, archivo)
    sys.stderr = Registro(sys.stderr, archivo)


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
    p.add_argument("--microfono", action="store_true", help="probar, elegir y calibrar el micrófono")
    p.add_argument("--contactos", action="store_true", help="contactos de WhatsApp")
    p.add_argument("--estudio", action="store_true", help="carpetas de estudio (tus PDFs)")
    p.add_argument("--puente", action="store_true", help="conectar el puente de Google")
    p.add_argument("--celular", action="store_true", help="Rojo en tu celular (código QR)")
    p.add_argument("--diagnostico", action="store_true", help="revisar que todo esté bien y copiar el informe")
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
    if modo.microfono:
        return probar_microfono()
    if modo.contactos:
        return manejar_contactos()
    if modo.estudio:
        return manejar_estudio()
    if modo.puente:
        return conectar_puente()
    if modo.diagnostico:
        import diagnostico
        print("Revisando…")
        resultados = diagnostico.revisar()
        print("\n" + diagnostico.tabla(resultados) + "\n")
        print(diagnostico.hablado(resultados))
        print("\n" + diagnostico.informe(resultados))
        input("\nAprieta Enter para cerrar. ")
        return
    if modo.celular:
        import celular
        print(celular.mostrar_qr())
        input("\nCuando tu celular diga «¡Listo!», aprieta Enter para cerrar esto. ")
        celular.borrar_qr()
        return

    global MODELO_IA
    if not modo.texto and rojo_ya_abierto():
        print(f"{ASISTENTE} ya está prendido. Te muestro su pantalla.")
        abrir_ventana(PROPIA)
        return
    if not modo.texto:
        registrar()                            # todo lo que pasa queda en rojo.log, para revisarlo después
    cerebro = Cerebro()
    if cerebro.nube:
        # Con Groq o Claude, Rojo arranca YA; el cerebro de la laptop se prepara de fondo, de respaldo.
        threading.Thread(target=preparar_local, args=(cerebro, 40), daemon=True).start()
    elif not preparar_local(cerebro, 40):
        sys.exit("No encuentro Ollama ni un cerebro en la nube. Abre Ollama o conecta Groq (jarvis.bat, opción 11).")
    import gratis
    if isinstance(cerebro.nube, gratis.Gratis):
        MODELO_IA_VISIBLE = f"Groq {gratis.modelo().split('/')[-1]}"
    elif cerebro.nube:
        import nube
        MODELO_IA_VISIBLE = {"claude-opus-5-5": "Claude Opus 5.5", "claude-haiku-5-5": "Claude Haiku 5.5"}.get(
            nube.modelo(), nube.modelo())
    else:
        MODELO_IA_VISIBLE = MODELO_IA
    print(f"Cerebro: {MODELO_IA_VISIBLE}   |   Reloj de la laptop: {ver_hora()}   |   Versión {VERSION}")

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

    def decir_una_vez(frase):                         # modo estudio: un recordatorio amable, sin repetir
        print(f"\n📚 {frase}")
        with candado:
            cambiar(estado="hablando", tu="📚 Modo estudio", jarvis=frase)
            voz.decir(frase)
            cambiar(estado="esperando")
    import modos
    modos.DECIR = decir_una_vez
    poderes.AL_LEER_AGENDA = lambda eventos: cambiar(hoy=None if eventos is None else [
        {"hora": h if h != "todo el día" else "Todo el día", "titulo": n} for _, h, n, _ in eventos])
    threading.Thread(target=poderes.vigilar_agenda, daemon=True).start()   # avisos antes de cada evento
    threading.Thread(target=poderes.renovar_accesos, daemon=True).start()  # sin «¿Ejecutar?» al prender
    import estudio
    threading.Thread(target=estudio.indice, daemon=True).start()           # lee tus apuntes de fondo
    import puente
    if puente.conectado():
        puente.sincronizar_de_fondo()                # tus contactos, iguales en la laptop y el celular

    def orden_del_celular(texto):                    # «en la laptop, pon música» dicho en el celular
        with candado:
            cambiar(estado="pensando", tu=f"📱 {texto}", jarvis="")
            respuesta = cerebro.responder(texto)
            cambiar(estado="esperando", jarvis=respuesta)
        return respuesta
    puente.escuchar_ordenes(orden_del_celular)
    oido = Oido()
    activacion = None if modo.voz else Activacion(oido)
    import numpy as np
    import sounddevice as sd
    bienvenida = poderes.saludo()
    import diagnostico
    novedad = diagnostico.para_el_saludo()             # una sola vez después de actualizarse
    if novedad:
        bienvenida = f"{bienvenida} {novedad}"
    print("Jarvis:", bienvenida)
    cambiar(estado="hablando", jarvis=bienvenida)
    voz.decir(bienvenida)

    errores_seguidos = 0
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
                    time.sleep(0.25)                             # que se apague el eco de su voz
                    texto = oido.escuchar(espera_seg=poderes.config().get("seguir_escuchando", 5))
        except KeyboardInterrupt:
            print("\nHasta luego.")
            return
        except Exception as e:
            # Nada lo tumba: micrófono desconectado, audífonos Bluetooth, internet caído...
            errores_seguidos += 1
            print(f"   (Algo falló: {type(e).__name__}: {str(e)[:120]}. Sigo escuchando.)")
            if errores_seguidos >= 3:
                cambiar(estado="esperando", jarvis="Tengo problemas con el micrófono. Revisa que esté conectado.")
            time.sleep(min(2 * errores_seguidos, 10))
        else:
            errores_seguidos = 0


if __name__ == "__main__":
    main()
