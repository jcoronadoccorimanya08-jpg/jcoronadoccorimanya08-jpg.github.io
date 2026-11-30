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
import datetime
import json
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

# ----------------------------------------------------------------- ajustes
CARPETA = Path(__file__).parent
MODELO_IA = "qwen2.5:7b"          # cámbialo por "llama3.2:3b" si tu laptop va lenta
MODELO_OIDO = "small"             # "base" = más rápido, "medium" = más preciso
VOZ = "es_MX-ald-medium"          # voz de hombre. Otras: "es_ES-davefx-medium" (España, hombre)
VELOCIDAD_VOZ = 0.85              # menos = habla más rápido (1.0 = normal)
ARCHIVO_MEMORIA = CARPETA / "memoria.json"
SENSIBILIDAD_ACTIVACION = 0.5     # bájalo a 0.3 si no te escucha, súbelo si se activa solo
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

PERSONALIDAD = """Eres Jarvis, el asistente personal de tu usuario, que es peruano.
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
            webbrowser.open(url)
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
           + "&hl=es-419&gl=PE&ceid=PE:es-419")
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
            return tema.strip(" ?¿.!¡,") or "Perú"
    return "Perú"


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
        self.historial.append({"role": "user", "content": texto})
        self.historial = self.historial[-20:]          # memoria corta: últimos 20 mensajes
        for _ in range(5):                              # hasta 5 rondas de herramientas
            r = self.ollama.chat(model=MODELO_IA, messages=[self.sistema(), *self.historial],
                                 tools=DEFINICIONES, keep_alive="30m")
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


class Voz:
    def __init__(self):
        import numpy as np
        import sounddevice as sd
        from piper import PiperVoice
        self.np, self.sd = np, sd
        self.voz = PiperVoice.load(str(descargar_voz()))
        self.frecuencia = self.voz.config.sample_rate

    def decir(self, texto: str):
        if not texto:
            return
        trozos = []
        if hasattr(self.voz, "synthesize_wav"):          # piper-tts 1.3 o más nuevo
            from piper import SynthesisConfig
            for parte in self.voz.synthesize(texto, SynthesisConfig(length_scale=VELOCIDAD_VOZ)):
                trozos.append(parte.audio_int16_array)
        else:                                            # versiones anteriores
            trozos.append(self.np.frombuffer(b"".join(self.voz.synthesize_stream_raw(texto)),
                                             dtype=self.np.int16))
        self.sd.play(self.np.concatenate(trozos), self.frecuencia)
        self.sd.wait()


# ----------------------------------------------------------------- oído
class Oido:
    def __init__(self):
        import numpy as np
        import sounddevice as sd
        from faster_whisper import WhisperModel
        self.np, self.sd = np, sd
        print("Cargando el oído (Whisper)...")
        self.modelo = WhisperModel(MODELO_OIDO, device="cpu", compute_type="int8")

    def grabar(self, max_seg=15, silencio_seg=1.2):
        """Graba hasta que dejes de hablar ~1 segundo."""
        np = self.np
        bloque = int(FRECUENCIA * 0.1)
        audio, callado, hablo = [], 0, False
        with self.sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32") as mic:
            ruido = max(np.sqrt(np.mean(mic.read(bloque)[0] ** 2)) * 3, 0.01)
            for _ in range(int(max_seg / 0.1)):
                trozo = mic.read(bloque)[0][:, 0]
                audio.append(trozo)
                if np.sqrt(np.mean(trozo ** 2)) > ruido:
                    hablo, callado = True, 0
                else:
                    callado += 1
                if hablo and callado * 0.1 > silencio_seg:
                    break
                if not hablo and len(audio) * 0.1 > 6:   # 6 s sin hablar: nada
                    return None
        return np.concatenate(audio)

    def escuchar(self):
        audio = self.grabar()
        if audio is None:
            return ""
        partes, _ = self.modelo.transcribe(audio, language="es", vad_filter=True, beam_size=1)
        return " ".join(p.text for p in partes).strip()


# ----------------------------------------------------------- activación
class Activacion:
    def __init__(self):
        import numpy as np
        import sounddevice as sd
        import openwakeword
        from openwakeword.model import Model
        self.np, self.sd = np, sd
        openwakeword.utils.download_models(["hey_jarvis"])
        self.modelo = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")

    def esperar(self):
        print('\n(Esperando "Hey Jarvis"...)')
        with self.sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="int16", blocksize=1280) as mic:
            while True:
                trozo = mic.read(1280)[0][:, 0]
                if max(self.modelo.predict(trozo).values()) > SENSIBILIDAD_ACTIVACION:
                    self.modelo.reset()
                    return


def pitido(sd, np):
    t = np.linspace(0, 0.25, int(44100 * 0.25), False)
    sd.play((np.sin(2 * np.pi * 1000 * t) * 0.6).astype(np.float32), 44100)
    sd.wait()
    print("🎙️  Te escucho... habla ahora")


# ----------------------------------------------------------------- arranque
def main():
    p = argparse.ArgumentParser(description="Jarvis local")
    p.add_argument("--texto", action="store_true", help="chat escrito, sin micrófono")
    p.add_argument("--voz", action="store_true", help="hablas tras presionar Enter")
    modo = p.parse_args()

    global MODELO_IA
    try:
        cerebro = Cerebro()
        instalados = [m.model for m in cerebro.ollama.list().models]
    except Exception:
        sys.exit("No encuentro Ollama. Ábrelo (la llamita junto a la hora) y vuelve a intentar.")
    if MODELO_IA not in instalados:
        preferidos = ["qwen2.5:7b", "qwen2.5:3b", "llama3.2:3b", "qwen2.5:1.5b"]
        elegido = next((m for m in preferidos if m in instalados), instalados[0] if instalados else None)
        if not elegido:
            sys.exit(f"No hay ningún cerebro descargado. Corre:  ollama pull {MODELO_IA}")
        MODELO_IA = elegido
    print(f"Cerebro: {MODELO_IA}   |   Reloj de la laptop: {ver_hora()}   |   Versión 5")

    if modo.texto:
        print("Jarvis listo (modo texto). Escribe 'salir' para terminar.")
        while (texto := input("\nTú: ").strip()).lower() not in ("salir", "exit"):
            if texto:
                print("Jarvis:", cerebro.responder(texto))
        return

    oido, voz = Oido(), Voz()
    activacion = None if modo.voz else Activacion()
    import numpy as np
    import sounddevice as sd
    voz.decir("A sus órdenes. Jarvis en línea.")

    while True:
        try:
            if activacion:
                activacion.esperar()
            else:
                input("\n[Enter para hablar, Ctrl+C para salir] ")
            pitido(sd, np)
            texto = oido.escuchar()
            if not texto:
                print("(No te escuché. Intenta otra vez, más cerca del micrófono.)")
                continue
            print("Tú:", texto)
            if any(x in texto.lower() for x in ("apágate", "apagate", "descansa jarvis")):
                voz.decir("Hasta luego. Aquí estaré.")
                return
            t0 = time.time()
            respuesta = cerebro.responder(texto)
            print(f"Jarvis ({time.time() - t0:.1f} s):", respuesta)
            voz.decir(respuesta)
        except KeyboardInterrupt:
            print("\nHasta luego.")
            return


if __name__ == "__main__":
    main()
