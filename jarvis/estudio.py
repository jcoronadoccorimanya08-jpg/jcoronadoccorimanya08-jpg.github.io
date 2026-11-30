"""
Estudiar con tus PDFs: Rojo lee tus apuntes (PDF, .txt, .md) de tu carpeta de estudio y con ellos
te explica, te resume y te toma examen oral.

- Tus archivos se leen en la laptop. Para pensar la respuesta, Rojo le manda a Groq (o al cerebro de la
  laptop si no hay internet) solo los pedacitos que tienen que ver con tu pregunta, nunca el PDF entero.
- Lo que leyó queda guardado en estudio.json (solo en esta carpeta; no se sube) para no releer todo.
- Los PDFs escaneados (fotos de páginas) no tienen texto: esos todavía no los puede leer.
"""

import json
import re
import threading
import urllib.error
from pathlib import Path

import poderes

CARPETA = Path(__file__).parent
INDICE = CARPETA / "estudio.json"
EXTENSIONES = (".pdf", ".txt", ".md")
TAM = 900                     # letras por pedacito
PALABRAS_VACIAS = ("de la que el en y a los se del las un por con no una su para es al lo como mas pero sus le ya o "
                   "este si porque esta entre cuando muy sin sobre tambien me hasta hay donde quien desde todo nos "
                   "durante todos uno les ni contra otros ese eso ante ellos e esto mi antes algunos que unos yo otro "
                   "otras otra el tanto esa estos mucho quienes nada muchos cual poco ella estar estas algunas algo "
                   "nosotros mis tu te ti tus ellas son fue ser ha han hace").split()

_candado = threading.Lock()
_cache = {"firma": None, "busqueda": None}
QUIZ = {"activo": False, "preguntas": [], "i": 0, "puntos": 0.0, "tema": ""}


# ---------------------------------------------------------------- archivos
def carpetas():
    elegidas = poderes.config().get("carpetas_estudio")
    if elegidas:
        return [Path(c) for c in elegidas]
    return [Path.home() / "Documents" / "Rojo Estudio"]


def archivos():
    lista = []
    for c in carpetas():
        if c.exists():
            lista += [f for f in sorted(c.rglob("*")) if f.is_file() and f.suffix.lower() in EXTENSIONES]
    return lista


def _paginas(f: Path):
    if f.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(PdfReader(str(f)).pages)]
    return [(1, f.read_text(encoding="utf-8", errors="ignore"))]


def _trocear(texto: str, tam=TAM):
    texto = re.sub(r"\s+", " ", texto).strip()
    frases = re.split(r"(?<=[.!?;:])\s+", texto)
    trozos, actual = [], ""
    for frase in frases:
        if actual and len(actual) + len(frase) > tam:
            trozos.append(actual)
            actual = frase
        else:
            actual = f"{actual} {frase}".strip()
        while len(actual) > tam * 1.5:                 # frases larguísimas (tablas): se cortan igual
            trozos.append(actual[:tam])
            actual = actual[tam:]
    if actual:
        trozos.append(actual)
    return trozos


def indice(avisar=print):
    """Lee los archivos nuevos o cambiados (los demás ya están guardados) y devuelve todo lo leído."""
    with _candado:
        try:
            viejo = json.loads(INDICE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            viejo = {}
        nuevo, cambio = {}, False
        for f in archivos():
            clave, mtime = str(f), f.stat().st_mtime
            if clave in viejo and viejo[clave].get("mtime") == mtime:
                nuevo[clave] = viejo[clave]
                continue
            avisar(f"   (leyendo {f.name}...)")
            try:
                paginas = _paginas(f)
            except Exception as e:
                avisar(f"   (no pude leer {f.name}: {str(e)[:60]})")
                continue
            trozos, vacias = [], 0
            for pagina, texto in paginas:
                if len(texto.strip()) < 30:
                    vacias += 1
                    continue
                trozos += [[pagina, t] for t in _trocear(texto)]
            nuevo[clave] = {"mtime": mtime, "nombre": f.stem, "paginas": len(paginas), "vacias": vacias, "trozos": trozos}
            cambio = True
        if cambio or set(nuevo) != set(viejo):
            INDICE.write_text(json.dumps(nuevo, ensure_ascii=False), encoding="utf-8")
        return nuevo


def buscar(consulta: str, k=6, max_letras=7000):
    """Los pedacitos de tus apuntes que más tienen que ver con la consulta: [(archivo, página, texto)]."""
    todo = indice()
    filas = [(d["nombre"], p, t) for d in todo.values() for p, t in d["trozos"]]
    if not filas:
        return []
    firma = tuple(sorted((k2, d["mtime"]) for k2, d in todo.items()))
    if _cache["firma"] != firma:
        from sklearn.feature_extraction.text import TfidfVectorizer
        vec = TfidfVectorizer(strip_accents="unicode", lowercase=True, ngram_range=(1, 2), sublinear_tf=True,
                              stop_words=PALABRAS_VACIAS)
        matriz = vec.fit_transform([f"{n} {n} {t}" for n, _, t in filas])   # el nombre del archivo pesa más
        _cache.update(firma=firma, busqueda=(vec, matriz, filas))
    vec, matriz, filas = _cache["busqueda"]
    puntajes = (matriz @ vec.transform([consulta]).T).toarray().ravel()
    elegidos, total = [], 0
    for i in puntajes.argsort()[::-1][: k * 3]:
        if puntajes[i] <= 0 or len(elegidos) >= k:
            break
        if total + len(filas[i][2]) > max_letras:
            continue
        elegidos.append(filas[i])
        total += len(filas[i][2])
    return elegidos


def sin_material():
    lista = archivos()
    if not lista:
        return (f"Todavía no tengo apuntes. Pon tus PDFs en la carpeta {carpetas()[0]}, o dime: abre mi carpeta de "
                "estudio. También puedes elegir otra carpeta en jarvis punto bat, opción 14.")
    return "No encontré nada de eso en tus apuntes. Prueba con otras palabras, o dime de qué materia es."


# ---------------------------------------------------------------- pensar
def pensar(sistema: str, pedido: str, max_tokens=900) -> str:
    """Groq si hay clave; si no hay o falla, el cerebro de la laptop (Ollama)."""
    import gratis
    if gratis.leer_clave():
        cuerpo = {"model": gratis.modelo(), "max_tokens": max_tokens,
                  "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": pedido}]}
        if gratis.modelo().startswith("openai/gpt-oss"):
            cuerpo["reasoning_effort"] = "low"
        try:
            try:
                r = gratis.pedir("/chat/completions", cuerpo)
            except urllib.error.HTTPError as e:
                if e.code != 400 or "reasoning_effort" not in cuerpo:
                    raise
                cuerpo.pop("reasoning_effort")
                r = gratis.pedir("/chat/completions", cuerpo)
            return (r["choices"][0]["message"].get("content") or "").strip()
        except Exception as e:
            print(f"   (Groq no respondió: {str(e)[:80]}. Pruebo con el cerebro de la laptop.)")
    import ollama
    modelos = [m.model for m in ollama.list().models]
    preferido = poderes.config().get("modelo_local", "qwen3:8b")
    modelo = preferido if preferido in modelos else (modelos[0] if modelos else preferido)
    r = ollama.chat(model=modelo, messages=[{"role": "system", "content": sistema}, {"role": "user", "content": pedido}])
    return (r.message.content or "").strip()


def _fuentes(trozos):
    return "\n\n".join(f"[{n}, página {p}] {t}" for n, p, t in trozos)


TUTOR = ("Eres Rojo, tutor de medicina de un estudiante boliviano-peruano. Hablas en español, claro y cálido. "
         "Tu respuesta se lee en voz alta: sin listas, sin markdown, sin emojis. Usa SOLO los apuntes que te doy; "
         "si no alcanzan, dilo. ")


# ---------------------------------------------------------------- lo que Rojo hace
def explicar(pregunta: str) -> str:
    trozos = buscar(pregunta)
    if not trozos:
        return sin_material()
    print("   [apuntes: " + "; ".join(f"{n} p.{p}" for n, p, _ in trozos) + "]")
    return pensar(TUTOR + "Explica en 3 a 6 frases y termina diciendo de qué archivo y página sale "
                          "(por ejemplo: según Hematología, página 12).",
                  f"Apuntes:\n{_fuentes(trozos)}\n\nPregunta: {pregunta}")


def resumir(nombre: str) -> str:
    todo = indice()
    if not todo:
        return sin_material()
    clave = re.sub(r"^((mis|mi|el|la|los|las)\s+)?((apuntes|pdfs?|archivos?|libros?|guias?|documentos?)\s+)?(de\s+)?", "",
                   poderes.limpiar(nombre)).strip()
    elegido = next((d for d in todo.values() if clave and clave in poderes.limpiar(d["nombre"])), None)
    if not elegido:
        # No es el nombre de un archivo: resumen del TEMA con lo que dicen tus apuntes.
        trozos = buscar(clave or nombre, k=8, max_letras=9000)
        if not trozos:
            return sin_material()
        return pensar(TUTOR + "Haz un resumen para repasar en 5 a 8 frases, con lo más importante para un examen, "
                              "y di de qué archivos sale.", f"Apuntes:\n{_fuentes(trozos)}\n\nTema: {clave or nombre}")
    texto, total = [], 0
    for p, t in elegido["trozos"]:
        if total + len(t) > 9000:
            break
        texto.append(f"[página {p}] {t}")
        total += len(t)
    if not texto:
        return f"{elegido['nombre']} no tiene texto que pueda leer: parece escaneado."
    return pensar(TUTOR + "Haz un resumen para repasar en 5 a 8 frases, con lo más importante para un examen.",
                  f"Archivo: {elegido['nombre']}\n" + "\n".join(texto))


def listar() -> str:
    todo = indice()
    if not todo:
        return sin_material()
    nombres = [d["nombre"] for d in todo.values()]
    escaneados = [d["nombre"] for d in todo.values() if d["paginas"] and d["vacias"] == d["paginas"]]
    texto = f"Tengo {len(nombres)} archivo{'s' if len(nombres) != 1 else ''}: " + ", ".join(nombres[:12]) + "."
    if escaneados:
        texto += f" De esos, no puedo leer {', '.join(escaneados[:5])}: parecen escaneados."
    return texto


def _json_lista(texto: str):
    m = re.search(r"\[.*\]", texto, re.S)
    try:
        lista = json.loads(m.group(0)) if m else []
    except ValueError:
        return []
    return [q for q in lista if isinstance(q, dict) and q.get("p") and q.get("r")]


def empezar_quiz(tema: str, cantidad=5) -> str:
    cantidad = max(1, min(int(cantidad or 5), 15))
    trozos = buscar(tema, k=8, max_letras=9000)
    if not trozos:
        return sin_material()
    respuesta = pensar(
        "Eres profesor de medicina y armas preguntas de examen oral SOLO con los apuntes que te dan. "
        "Responde únicamente con JSON válido, sin nada más.",
        f"Apuntes:\n{_fuentes(trozos)}\n\nHaz {cantidad} preguntas cortas sobre «{tema}», de las que suelen tomar en "
        "examen. Devuelve una lista JSON de objetos con: \"p\" (la pregunta), \"r\" (la respuesta correcta en una o "
        "dos frases) y \"f\" (archivo y página).", max_tokens=1800)
    preguntas = _json_lista(respuesta)[:cantidad]
    if not preguntas:
        return "No pude armar las preguntas esta vez. Pídemelo otra vez, por favor."
    QUIZ.update(activo=True, preguntas=preguntas, i=0, puntos=0.0, tema=tema)
    return (f"Listo: {len(preguntas)} preguntas de {tema}. Si quieres parar, di «termina el examen». "
            f"Pregunta 1: {preguntas[0]['p']}")


def responder_quiz(respuesta: str) -> str:
    t = poderes.limpiar(respuesta)
    if re.search(r"\b(termina|terminar|para|basta|deja)\b.*\b(examen|preguntas|quiz)\b|^(basta|termina|ya no)$", t):
        return terminar_quiz()
    q = QUIZ["preguntas"][QUIZ["i"]]
    if re.search(r"\b(repite|repetir|otra vez)\b", t):
        return f"Pregunta {QUIZ['i'] + 1}: {q['p']}"
    veredicto = pensar(
        "Eres profesor de medicina, justo y amable. Compara la respuesta del alumno con la correcta. Responde en una "
        "o dos frases para leer en voz alta. Empieza EXACTAMENTE con «Correcto», «Casi» o «Incorrecto», y si no es "
        "correcta, di la respuesta correcta en corto.",
        f"Pregunta: {q['p']}\nRespuesta correcta: {q['r']}\nRespuesta del alumno: {respuesta}", max_tokens=300)
    inicio = poderes.limpiar(veredicto)[:12]
    QUIZ["puntos"] += 1 if inicio.startswith("correct") else 0.5 if inicio.startswith("casi") else 0
    QUIZ["i"] += 1
    if QUIZ["i"] >= len(QUIZ["preguntas"]):
        return f"{veredicto} {terminar_quiz()}"
    return f"{veredicto} Pregunta {QUIZ['i'] + 1}: {QUIZ['preguntas'][QUIZ['i']]['p']}"


def terminar_quiz() -> str:
    hechas = max(QUIZ["i"], 1)
    puntos = QUIZ["puntos"]
    QUIZ.update(activo=False)
    nota = puntos / hechas
    animo = ("¡Excelente, vas listo!" if nota >= 0.85 else "Bien, repasa lo que fallaste y vuelve a intentarlo."
             if nota >= 0.6 else "Hay que repasar este tema; si quieres te lo explico con tus apuntes.")
    puntaje = f"{puntos:g}".replace(".", ",")
    return f"Terminamos: {puntaje} de {hechas}. {animo}"


def abrir_carpeta() -> str:
    carpeta = carpetas()[0]
    carpeta.mkdir(parents=True, exist_ok=True)
    if poderes.EN_WINDOWS:
        import os
        os.startfile(str(carpeta))
    return f"Te abrí tu carpeta de estudio. Pon ahí tus PDFs y luego pregúntame lo que quieras de ellos."


NUMEROS = {"un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
           "nueve": 9, "diez": 10, "quince": 15}


def preguntar(t: str, texto: str):
    """Frase ya limpia (sin tildes). Devuelve la respuesta, o None si no es sobre tus apuntes."""
    if re.search(r"\b(abre|abreme)\b.*\bcarpeta de estudio\b", t):
        return abrir_carpeta()
    m = re.search(r"\b(hazme|tomame|dame|ponme)\s+(un\s+)?(examen|quiz|prueba|(?P<n>\d+|[a-z]+)\s+preguntas|preguntas)"
                  r"\s+(de|sobre)\s+(?P<tema>.+)$", t)
    if m:
        n = m.group("n")
        cantidad = int(n) if n and n.isdigit() else NUMEROS.get(n or "", 5)
        return empezar_quiz(m.group("tema"), cantidad)
    if re.search(r"\bque (pdfs|apuntes|archivos|libros) tienes\b|\bque tienes para estudiar\b", t):
        return listar()
    m = re.search(r"\b(resume|resumeme|hazme un resumen de|resumen de)\s+(el\s+|mi\s+)?(pdf|archivo|documento|libro)?\s*"
                  r"(de\s+)?(?P<nombre>.+)$", t)
    if m and re.search(r"\b(pdf|archivo|documento|libro|apuntes|guia)\b", t):
        return resumir(m.group("nombre"))
    if re.search(r"\b(mis|mi) (apuntes|pdfs?|guias?|libros?|archivos?|diapositivas)\b|\bsegun mis\b", t):
        return explicar(texto)
    return None
