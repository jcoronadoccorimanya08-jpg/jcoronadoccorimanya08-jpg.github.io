"""
«¿Qué hay en mi pantalla?»: Rojo toma una foto de tu pantalla SOLO cuando se lo pides, se la muestra a un modelo
de Groq que ve imágenes y te responde («¿qué dice esto?», «¿cuál es la respuesta correcta?», «resume lo que
tengo en pantalla»). La foto no se guarda en ningún lado: va directo a Groq y se olvida.

Groq cambia seguido sus modelos que ven imágenes: Rojo le pregunta cuáles tiene, prueba en orden y recuerda el
que funcionó (en config.json, «modelo_vision»).
"""

import base64
import io
import re
import urllib.error

import poderes

PISTAS = ["qwen3.8", "qwen3.6", "qwen3.5", "llama-4-scout", "llama-4-maverick", "vision", "-vl", "muse-spark",
          "gemma-3"]
RESPALDO = ["qwen/qwen3.8-27b", "qwen/qwen3.6-27b", "meta-llama/llama-4-scout-17b-16e-instruct",
            "meta-llama/llama-4-maverick-17b-128e-instruct"]
INSTRUCCIONES = ("Miras la pantalla de la laptop de un estudiante de medicina y le respondes en voz alta: en "
                 "español, breve (de 2 a 5 frases), sin listas, emojis ni markdown. Si hay una pregunta de examen, "
                 "di cuál es la respuesta correcta y por qué, en una frase. Si algo no se lee bien, dilo.")


def captura(max_ancho=1600) -> bytes:
    """La pantalla principal, como JPEG liviano (en memoria, nunca en el disco)."""
    from PIL import ImageGrab
    imagen = ImageGrab.grab()
    if imagen.width > max_ancho:
        imagen = imagen.resize((max_ancho, round(imagen.height * max_ancho / imagen.width)))
    salida = io.BytesIO()
    imagen.convert("RGB").save(salida, "JPEG", quality=70)
    return salida.getvalue()


def candidatos():
    import gratis
    lista = [poderes.config().get("modelo_vision")]
    try:
        disponibles = [m["id"] for m in gratis.pedir("/models").get("data", [])]
    except Exception:
        disponibles = []
    for pista in PISTAS:
        lista += [m for m in disponibles if pista in m.lower() and "guard" not in m.lower()]
    lista += RESPALDO
    unicos = []
    for m in lista:
        if m and m not in unicos:
            unicos.append(m)
    return unicos


def ver(pregunta: str = "", foto: bytes = None) -> str:
    import gratis
    if foto is None and not poderes.EN_WINDOWS:
        return "Eso solo funciona en Windows."
    if not gratis.leer_clave():
        return "Para mirar tu pantalla necesito Groq: jarvis punto bat, opción 11."
    try:
        foto = foto or captura()
    except Exception as e:
        return f"No pude tomar la foto de tu pantalla: {str(e)[:80]}"
    pregunta = re.sub(r"^\W*rojo\W+", "", (pregunta or "").strip(), flags=re.IGNORECASE) or "¿Qué hay en mi pantalla?"
    mensajes = [{"role": "system", "content": INSTRUCCIONES},
                {"role": "user", "content": [
                    {"type": "text", "text": pregunta},
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(foto).decode()}}]}]
    for modelo in candidatos()[:6]:
        try:
            r = gratis.pedir("/chat/completions", {"model": modelo, "messages": mensajes, "max_tokens": 600,
                                                   "temperature": 0.3})
        except urllib.error.HTTPError as e:
            if e.code == 429:
                return "Groq está ocupado ahorita. Pídemelo otra vez en un minuto."
            if e.code in (401, 403):
                return "Groq no aceptó tu clave. Revísala con jarvis punto bat, opción 11."
            continue                                     # ese modelo no existe o no ve imágenes: el siguiente
        except Exception as e:
            return f"No pude hablar con Groq: {str(e)[:80]}"
        texto = (r["choices"][0]["message"].get("content") or "").strip()
        if texto:
            if poderes.config().get("modelo_vision") != modelo:
                poderes.guardar_config(modelo_vision=modelo)
            return re.sub(r"[*#`]+", "", texto)
    return "Ahorita Groq no tiene disponible un modelo que vea imágenes. Inténtalo más tarde."


def preguntar(t: str, texto: str):
    """«¿Qué hay en mi pantalla?», «mira mi pantalla y dime la respuesta», «¿qué dice esto?»"""
    if re.search(r"\b(captura|apaga|apagar|brillo|minimiza|escritorio)\b", t):
        return None
    if re.search(r"\bpantalla\b", t) and re.search(
            r"\b(que hay|que ves|que tengo|que sale|que dice|que aparece|mira|miras|lee|leeme|revisa|analiza|explica|"
            r"explicame|describe|describeme|resume|resumeme|ayudame|responde|respondeme|cual es|traduce|traduceme)\b", t):
        return ver(texto)
    if re.fullmatch(r"(rojo\s+)?(que dice (esto|aqui|eso)|que es esto|lee esto|leeme esto|explicame esto|"
                    r"cual es la respuesta( correcta)?( de esta pregunta)?)", " ".join(t.split())):
        return ver(texto)
    return None
