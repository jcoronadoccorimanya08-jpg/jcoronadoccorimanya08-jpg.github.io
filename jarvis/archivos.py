"""
Buscar tus archivos: «busca el PDF de hematología», «¿dónde está el Excel de notas?», «abre el Word del informe»,
«busca mis fotos de ayer» no (busca por NOMBRE de archivo, no por fecha ni por lo que hay adentro).

Busca en tu Escritorio, Documentos, Descargas, Imágenes, Videos, Música, OneDrive y tus carpetas de estudio.
Nada sale de tu laptop. Después de una búsqueda: «abre el 2», «abre el primero».
"""

import datetime
import os
import re
import time
from pathlib import Path

import poderes

TIPOS = {"pdf": (".pdf",), "word": (".docx", ".doc", ".odt", ".rtf"),
         "excel": (".xlsx", ".xls", ".xlsm", ".csv", ".ods"), "powerpoint": (".pptx", ".ppt", ".odp"),
         "foto": (".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif", ".bmp"),
         "video": (".mp4", ".mov", ".mkv", ".avi", ".webm"), "audio": (".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac"),
         "comprimido": (".zip", ".rar", ".7z")}
SINONIMOS = {"pdfs": "pdf", "pdf": "pdf", "documento de word": "word", "word": "word", "excel": "excel",
             "planilla": "excel", "hoja de calculo": "excel", "powerpoint": "powerpoint", "power point": "powerpoint",
             "presentacion": "powerpoint", "diapositivas": "powerpoint", "ppt": "powerpoint", "fotos": "foto",
             "foto": "foto", "imagenes": "foto", "imagen": "foto", "videos": "video", "video": "video",
             "audios": "audio", "audio": "audio", "grabacion": "audio", "zip": "comprimido", "rar": "comprimido"}
NOMBRE_TIPO = {".pdf": "PDF", ".docx": "Word", ".doc": "Word", ".xlsx": "Excel", ".xls": "Excel", ".csv": "Excel",
               ".pptx": "PowerPoint", ".ppt": "PowerPoint", ".jpg": "foto", ".jpeg": "foto", ".png": "imagen",
               ".mp4": "video", ".mp3": "audio", ".m4a": "audio", ".zip": "zip", ".rar": "rar"}
SALTAR = {"appdata", "node_modules", ".git", "$recycle.bin", "__pycache__", "perfil_chrome", "windows", "program files",
          "program files (x86)", ".cache", "venv", ".venv", "site-packages"}
RELLENO = (r"\b(rojo|busca|buscame|buscar|encuentra|encuentrame|abre|abreme|abrir|donde|esta|estan|tengo|guarde|deje|"
           r"el|la|los|las|lo|un|una|unos|mi|mis|de|del|que|se|llama|llamado|sobre|archivo|archivos|documento|"
           r"documentos|en|laptop|computadora|por|favor|porfa|para|con|todos|ultimo|ultima|reciente|recientes)\b")
LUGARES = {"downloads": "Descargas", "desktop": "el Escritorio", "escritorio": "el Escritorio", "documents": "Documentos",
           "documentos": "Documentos", "pictures": "Imágenes", "imagenes": "Imágenes", "videos": "Videos",
           "music": "Música", "musica": "Música"}
ULTIMOS = {"lista": [], "cuando": 0.0}
NUMEROS = {"1": 0, "uno": 0, "primero": 0, "primer": 0, "2": 1, "dos": 1, "segundo": 1, "3": 2, "tres": 2,
           "tercero": 2, "4": 3, "cuatro": 3, "cuarto": 3, "5": 4, "cinco": 4, "quinto": 4, "ultimo": -1}


def carpetas():
    casa = Path.home()
    lista = [casa / "Desktop", poderes.documentos(), casa / "Downloads", casa / "Pictures", casa / "Videos",
             casa / "Music"]
    if os.environ.get("OneDrive"):
        lista.append(Path(os.environ["OneDrive"]))
    try:
        import estudio
        lista += [Path(c) for c in estudio.carpetas()]
    except Exception:
        pass
    unicas = []
    for c in lista:
        try:
            c = c.resolve()
        except OSError:
            continue
        if not c.is_dir() or any(c == u or u in c.parents for u in unicas):
            continue
        unicas = [u for u in unicas if c not in u.parents] + [c]     # una carpeta dentro de otra: la de afuera
    return unicas


def entender(t: str):
    """'busca el pdf de hematologia' -> (['hematologia'], 'pdf')"""
    tipo = None
    for palabra, cual in sorted(SINONIMOS.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{palabra}\b", t):
            tipo = cual
            t = re.sub(rf"\b{palabra}\b", " ", t)
            break
    palabras = []
    for p in re.sub(RELLENO, " ", t).split():
        if len(p) > 4 and p.endswith("s"):
            p = p[:-1]                                    # «apuntes» también encuentra «apunte»
        if len(p) > 1:
            palabras.append(p)
    return palabras, tipo


def buscar(palabras, tipo=None, raices=None, limite_seg=8.0, maximo=5):
    """Los archivos cuyo nombre tiene tus palabras (primero los que tienen todas; entre ellos, los más nuevos)."""
    extensiones = TIPOS.get(tipo)
    hallados = []
    fin = time.time() + limite_seg
    for raiz in raices if raices is not None else carpetas():
        for carpeta, subcarpetas, nombres in os.walk(raiz):
            subcarpetas[:] = [s for s in subcarpetas if s.lower() not in SALTAR and not s.startswith((".", "$", "~"))]
            for nombre in nombres:
                base, ext = os.path.splitext(nombre)
                if (extensiones and ext.lower() not in extensiones) or nombre.startswith(("~$", ".")):
                    continue
                limpio = poderes.limpiar(base.replace("_", " ").replace("-", " ").replace(".", " "))
                puntos = sum(p in limpio for p in palabras)
                if palabras and not puntos:
                    continue
                ruta = os.path.join(carpeta, nombre)
                try:
                    hallados.append((puntos, os.path.getmtime(ruta), ruta))
                except OSError:
                    continue
            if time.time() > fin:
                break
        if time.time() > fin:
            break
    if not hallados:
        return []
    mejor = max(p for p, _, _ in hallados)
    if palabras and mejor < max(1, len(palabras) - 1):   # casi nada coincide: mejor no adivinar
        return []
    hallados = [h for h in hallados if h[0] == mejor]
    hallados.sort(key=lambda h: -h[1])
    return [Path(r) for _, _, r in hallados[:maximo]]


def lugar(ruta: Path) -> str:
    padre = ruta.parent
    if padre == poderes.documentos():
        return "en Documentos"
    nombre = LUGARES.get(padre.name.lower())
    return f"en {nombre}" if nombre else f"en la carpeta {padre.name}"


def cuando(ruta: Path) -> str:
    try:
        dia = datetime.date.fromtimestamp(ruta.stat().st_mtime)
    except OSError:
        return ""
    hoy = datetime.date.today()
    if dia == hoy:
        return "de hoy"
    if dia == hoy - datetime.timedelta(days=1):
        return "de ayer"
    if (hoy - dia).days < 7:
        return f"del {poderes.DIAS[dia.weekday()]}"
    return f"del {dia.day} de {poderes.MESES[dia.month - 1]}" + (f" de {dia.year}" if dia.year != hoy.year else "")


def describir(ruta: Path) -> str:
    tipo = NOMBRE_TIPO.get(ruta.suffix.lower(), ruta.suffix.lstrip(".").upper() or "archivo")
    return f"«{ruta.stem}», {tipo}, {lugar(ruta)}, {cuando(ruta)}".rstrip(", ")


def abrir(ruta: Path) -> str:
    if not ruta.exists():
        return "Ese archivo ya no está ahí."
    if poderes.EN_WINDOWS:
        os.startfile(str(ruta))
    return f"Abriendo «{ruta.stem}»."


def abrir_numero(cual) -> str:
    lista = ULTIMOS["lista"]
    if not lista or time.time() - ULTIMOS["cuando"] > 900:
        return "Primero pídeme que busque el archivo, por ejemplo: busca el PDF de hematología."
    i = NUMEROS.get(str(cual).strip().lower(), None)
    if i is None:
        try:
            i = int(cual) - 1
        except ValueError:
            return "¿Cuál abro? Dime el número."
    if not -len(lista) <= i < len(lista):
        return f"Solo encontré {len(lista)}."
    return abrir(lista[i])


def buscar_y_contar(que: str, tipo: str = "", abrir_si_uno=False) -> str:
    palabras, tipo_frase = entender(poderes.limpiar(que or ""))
    tipo = SINONIMOS.get(poderes.limpiar(tipo or ""), tipo_frase) or None
    if not palabras and not tipo:
        return "¿Qué archivo busco? Dime parte de su nombre."
    lista = buscar(palabras, tipo)
    if not lista:
        que_cosa = " ".join(palabras) or "eso"
        return (f"No encontré {que_cosa} en tu Escritorio, Documentos, Descargas, Imágenes ni OneDrive. "
                "Busco por el nombre del archivo: prueba con otra palabra del nombre.")
    ULTIMOS.update(lista=lista, cuando=time.time())
    if len(lista) == 1:
        return abrir(lista[0]) if abrir_si_uno else f"Encontré {describir(lista[0])}. ¿Lo abro? Dime «abre el 1»."
    opciones = ". ".join(f"{i}: {describir(r)}" for i, r in enumerate(lista, 1))
    return f"Encontré {len(lista)}. {opciones}. Dime «abre el 1», o el que quieras."


def preguntar(t: str):
    """t: la frase limpia (sin tildes). Devuelve la respuesta o None."""
    t = " ".join(t.split())
    m = re.fullmatch(r"(rojo\s+)?(abre|abreme|abrelo)\s+(el\s+)?(numero\s+)?(?P<n>[1-5]|uno|dos|tres|cuatro|cinco|"
                     r"primero|primer|segundo|tercero|cuarto|quinto|ultimo)(\s+archivo)?", t)
    if m and ULTIMOS["lista"]:
        return abrir_numero(m.group("n"))
    tipo_dicho = re.search(r"\b(archivos?|documentos?|pdfs?|word|excel|power ?point|presentacion|diapositivas|fotos?|"
                           r"imagen(es)?|videos?|audios?|grabacion|planilla|hoja de calculo|zip|rar)\b", t)
    busca = re.search(r"\b(busca|buscame|encuentra|encuentrame|donde esta|donde estan|donde tengo|donde guarde|"
                      r"donde deje)\b", t)
    abre = re.search(r"\b(abre|abreme)\s+(el|la|mi|los|las)?\s*(archivo|documento|pdf|word|excel|powerpoint|"
                     r"presentacion|diapositivas|foto|imagen|video|audio|planilla)\s+(de|del|sobre|que se llama|llamad[oa])\b", t)
    if not ((busca and tipo_dicho) or abre) or re.search(r"\b(youtube|google|internet|web|wikipedia|spotify)\b", t):
        return None
    return buscar_y_contar(t, abrir_si_uno=bool(abre))
