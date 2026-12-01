"""
Cerebro en la nube GRATIS: Groq (console.groq.com, sin tarjeta).

Groq corre modelos abiertos grandes (mucho más listos que los que caben en la
laptop) y su plan gratis tiene un límite de pedidos por minuto y por día. Si se
pasa el límite o no hay internet, Jarvis vuelve solo a Ollama.

Se activa si existe clave_groq.txt (jarvis.bat, opción 11). Con él, lo que le
dices a Jarvis y tus recuerdos viajan a Groq.
"""

import datetime
import json
import urllib.error
import urllib.request
from pathlib import Path

import nube
import poderes

CARPETA = Path(__file__).parent
ARCHIVO_CLAVE = CARPETA / "clave_groq.txt"        # privado: no se sube a GitHub
URL = "https://api.groq.com/openai/v1"
PREFERIDOS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b", "llama-3.1-8b-instant"]
MAX_MENSAJES = 30

# Las mismas herramientas que Claude, más una para buscar en internet.
HERRAMIENTAS = [{"type": "function", "function": {
    "name": h["name"], "description": h["description"], "parameters": h["input_schema"]}}
    for h in nube.HERRAMIENTAS if "input_schema" in h]
HERRAMIENTAS.append({"type": "function", "function": {
    "name": "buscar_en_internet",
    "description": "Busca en internet datos actuales: noticias, precios, resultados, horarios.",
    "parameters": {"type": "object", "properties": {"consulta": {"type": "string"}}, "required": ["consulta"]}}})


def leer_clave():
    try:
        return ARCHIVO_CLAVE.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


def modelo():
    return poderes.config().get("modelo_groq", PREFERIDOS[0])


def pedir(ruta, cuerpo=None, clave=None):
    pedido = urllib.request.Request(
        URL + ruta, data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
        method="POST" if cuerpo is not None else "GET",
        headers={"Authorization": f"Bearer {clave or leer_clave()}", "Content-Type": "application/json",
                 "User-Agent": "jarvis-local"})
    with urllib.request.urlopen(pedido, timeout=40) as r:
        return json.loads(r.read())


class Gratis:
    def __init__(self, personalidad, leer_memoria, recordar, olvidar):
        self.personalidad = personalidad
        self.leer_memoria = leer_memoria
        self.acciones = {
            "poner_musica": lambda que: poderes.poner_musica(que),
            "controlar_musica": lambda accion: "Listo." if poderes.tecla(accion) else "Solo funciona en Windows.",
            "volumen": lambda accion: "Listo." if poderes.tecla(accion, 1 if accion == "silencio" else 5)
                                      else "Solo funciona en Windows.",
            "abrir": lambda que: poderes.abrir(poderes.limpiar(que)) or f"No encontré {que} en la laptop.",
            "agenda": lambda dia: poderes.leer_agenda(poderes.limpiar(dia)),
            "crear_evento": lambda titulo, fecha, hora="", duracion_min=60: poderes.crear_evento(
                titulo, fecha, hora, duracion_min),
            "clima": lambda ciudad: poderes.clima(ciudad),
            "recordatorio": lambda minutos, que: poderes.recordar_en(float(minutos), que),
            "recordar": lambda dato: recordar(dato),
            "olvidar": lambda dato: olvidar(dato),
            "apagar_laptop": lambda minutos, reiniciar=False: poderes.ejecutar(
                f"{'reinicia' if reiniciar else 'apaga'} la laptop en {int(minutos) or 1} minutos"),
            "cancelar_apagado": lambda: poderes.ejecutar("cancela el apagado"),
            "cerrar": lambda que: poderes.cerrar(que),
            "modo": lambda cual, tema="": __import__("modos").usar(cual, tema),
            "ver_pantalla": lambda pregunta="": __import__("ojos").ver(pregunta),
            "buscar_archivos": lambda que, tipo="": __import__("archivos").buscar_y_contar(que, tipo),
            "abrir_archivo": lambda numero: __import__("archivos").abrir_numero(numero),
            "mover_evento": lambda buscar="", fecha="", hora="", dia="":
                __import__("puente").preparar_cambio("mover", buscar, fecha, hora, dia),
            "borrar_evento": lambda buscar="", dia="": __import__("puente").preparar_cambio("borrar", buscar, dia=dia),
            "confirmar_cambio_agenda": lambda: __import__("puente").confirmar_cambio(),
            "correos": lambda buscar="": __import__("puente").para_cerebro_correos(buscar),
            "escribir_en_word": lambda texto: __import__("oficina").word_escribir(texto),
            "documento_word": lambda tema, con_apuntes=False: __import__("oficina").documento_sobre(tema, con_apuntes),
            "tabla_excel": lambda descripcion: __import__("oficina").tabla_sobre(descripcion),
            "anotar_en_excel": lambda texto: __import__("oficina").excel_anotar(texto),
            "mis_apuntes": lambda pregunta: (lambda e: "\n\n".join(f"[{n}, página {p}] {t}" for n, p, t in e.buscar(pregunta))
                                             or e.sin_material())(__import__("estudio")),
            "examen_de_mis_apuntes": lambda tema, cantidad=5: __import__("estudio").empezar_quiz(tema, cantidad),
            "whatsapp": lambda para, mensaje: poderes.whatsapp(para, mensaje),
            "enviar_whatsapp": lambda: poderes.enviar_whatsapp(),
            "guardar_contacto": lambda nombre, numero: poderes.guardar_contacto(nombre, numero),
            "controlar_pc": lambda accion: poderes.controlar_pc(accion),
            "mis_apps": lambda app: __import__("apps").resumen_semana() if app == "semana" else
                __import__("apps").pagos(30) if app == "pagos" else (
                __import__("apps").resumen(app) if app in __import__("apps").NOMBRES
                else __import__("apps").resumen_todas()),
            "buscar_en_internet": lambda consulta: "\n".join(poderes.buscar_web(consulta)) or "Sin resultados.",
        }
        self.mensajes = []
        self.pensar_corto = True

    def _sistema(self):
        quien = poderes.nombre() or "el usuario"
        recuerdos = "\n".join(f"- ({m['fecha']}) {m['dato']}" for m in self.leer_memoria()) or "(nada todavía)"
        dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        ahora = datetime.datetime.now()
        return {"role": "system", "content": (
            f"{self.personalidad}\n\nLe hablas a {quien}, que vive en {poderes.ciudad()}. "
            f"Ahora es {dias[ahora.weekday()]} {ahora:%d/%m/%Y %H:%M}. "
            "Usa tus herramientas para controlar la laptop, la música y la agenda, y busca en internet "
            "antes de responder sobre noticias, precios o cualquier dato actual. No inventes datos.\n\n"
            f"Lo que recuerdas del usuario:\n{recuerdos}")}

    def responder(self, texto: str) -> str:
        if len(self.mensajes) > MAX_MENSAJES:
            self.mensajes = []
        self.mensajes.append({"role": "user", "content": texto})
        for _ in range(6):
            pedido = {"model": modelo(), "messages": [self._sistema(), *self.mensajes],
                      "tools": HERRAMIENTAS, "max_tokens": 1024}
            if modelo().startswith("openai/gpt-oss") and self.pensar_corto:
                pedido["reasoning_effort"] = "low"          # piensa corto: responde más rápido
            try:
                r = pedir("/chat/completions", pedido)
            except urllib.error.HTTPError as e:
                if e.code != 400 or "reasoning_effort" not in pedido:
                    raise
                self.pensar_corto = False                    # este modelo no lo acepta: sin eso
                pedido.pop("reasoning_effort")
                r = pedir("/chat/completions", pedido)
            msg = r["choices"][0]["message"]
            llamadas = msg.get("tool_calls") or []
            guardado = {"role": "assistant", "content": msg.get("content") or ""}
            if llamadas:
                guardado["tool_calls"] = llamadas
            self.mensajes.append(guardado)
            if not llamadas:
                return (msg.get("content") or "").strip()
            for ll in llamadas:
                nombre = ll["function"]["name"]
                try:
                    args = json.loads(ll["function"].get("arguments") or "{}")
                    salida = str(self.acciones[nombre](**args))
                except Exception as e:
                    salida = f"Error: {e}"
                print(f"   [groq -> {nombre} -> {salida[:80]}]")
                self.mensajes.append({"role": "tool", "tool_call_id": ll["id"], "content": salida})
        return "Me enredé. ¿Me lo pides de otra forma?"


def guardar_clave():
    print("Conectar Groq: un cerebro mucho más listo, GRATIS (con límite diario).")
    print("  1. Entra a console.groq.com y crea tu cuenta (con tu Gmail, sin tarjeta).")
    print("  2. A la izquierda: API Keys > Create API Key. Cópiala.")
    print("  La clave se guarda solo en esta carpeta. Déjala vacía para desconectar Groq.\n")
    clave = input("Clave de Groq: ").strip()
    if not clave:
        if ARCHIVO_CLAVE.exists():
            ARCHIVO_CLAVE.unlink()
        print("Groq desconectado.")
        return
    try:
        disponibles = {m["id"] for m in pedir("/models", clave=clave).get("data", [])}
    except Exception as e:
        print(f"La clave no funcionó: {e}")
        return
    elegido = next((m for m in PREFERIDOS if m in disponibles), None)
    if not elegido:
        print("No encontré ninguno de los modelos que conozco. Modelos disponibles:")
        print(", ".join(sorted(disponibles)))
        return
    ARCHIVO_CLAVE.write_text(clave, encoding="utf-8")
    poderes.guardar_config(modelo_groq=elegido)
    print(f"Conectado. Modelo: {elegido}. Probando...")
    import puente
    if puente.conectado():
        print(puente.actualizar_claves())
    try:
        prueba = Gratis("Eres Jarvis. Responde en una frase, en español.", lambda: [], str, str)
        print("Groq dice:", prueba.responder("Salúdame y dime que ya estás conectado."))
    except Exception as e:
        print(f"No funcionó: {e}")


def transcribir(audio_16k, idioma="es", pista=""):
    """Voz -> texto con Whisper grande en Groq: rápido y preciso. audio_16k: numpy float32 a 16 kHz.
    Devuelve el texto, o None si no hay clave o falla (entonces se usa el oído de la laptop)."""
    clave = leer_clave()
    if not clave:
        return None
    import io
    import uuid
    import wave
    import numpy as np
    pcm = (np.clip(audio_16k, -1, 1) * 32767).astype(np.int16).tobytes()
    wav = io.BytesIO()
    with wave.open(wav, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    for modelo_voz in ("whisper-large-v3-turbo", "whisper-large-v3"):
        texto, probar_otro = _transcribir(clave, wav.getvalue(), modelo_voz, idioma, pista)
        if texto is not None or not probar_otro:
            return texto
    return None


def _transcribir(clave, wav_bytes, modelo_voz, idioma, pista):
    import uuid
    limite = uuid.uuid4().hex
    campos = {"model": modelo_voz, "language": idioma, "response_format": "json",
              "temperature": "0", "prompt": pista}
    cuerpo = b"".join(f"--{limite}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
                      for k, v in campos.items() if v)
    cuerpo += (f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voz.wav\"\r\n"
               f"Content-Type: audio/wav\r\n\r\n").encode() + wav_bytes + f"\r\n--{limite}--\r\n".encode()
    pedido = urllib.request.Request(URL + "/audio/transcriptions", data=cuerpo, method="POST", headers={
        "Authorization": f"Bearer {clave}", "Content-Type": f"multipart/form-data; boundary={limite}",
        "User-Agent": "jarvis-local"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as r:
            return (json.loads(r.read()).get("text") or "").strip(), False
    except urllib.error.HTTPError as e:
        print(f"   (Groq no pudo transcribir con {modelo_voz}: {e.code})")
        return None, e.code in (400, 404)          # ese modelo ya no existe: probar el otro
    except Exception as e:
        print(f"   (Groq no pudo transcribir: {str(e)[:80]})")
        return None, False                         # sin internet: el oído de la laptop
