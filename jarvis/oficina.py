"""
Word y Excel por voz.

- «Escribe en Word: …»: lo escribe donde está el cursor en el Word que tengas abierto (si no hay, abre uno).
- «Hazme un documento sobre …» (o «… con mis apuntes»): la IA lo redacta y Rojo arma el Word con títulos.
- «Arma una tabla de …»: la IA arma las columnas (y filas si corresponde) y Rojo crea el Excel.
- «Anota en Excel: …»: agrega una fila a la hoja que tienes abierta (o a la última tabla que armó Rojo).

Todo se guarda en Documentos\\Rojo. Para redactar se usa el mismo cerebro (Groq o el de la laptop).
"""

import datetime
import json
import os
import re
from pathlib import Path

import poderes


def carpeta() -> Path:
    c = poderes.documentos() / "Rojo"
    c.mkdir(parents=True, exist_ok=True)
    return c


def nombre_archivo(titulo: str, extension: str) -> Path:
    limpio = re.sub(r'[\\/:*?"<>|]+', " ", titulo or "").strip()[:60] or "Documento de Rojo"
    ruta, n = carpeta() / f"{limpio}{extension}", 2
    while ruta.exists():
        ruta = carpeta() / f"{limpio} ({n}){extension}"
        n += 1
    return ruta


def _abrir(ruta: Path):
    if poderes.EN_WINDOWS:
        os.startfile(str(ruta))


def _programa(nombre: str, abrir_si_no_esta=False):
    """Word.Application o Excel.Application de Windows (None si no hay Office o no es Windows)."""
    if not poderes.EN_WINDOWS:
        return None
    try:
        import pythoncom
        import win32com.client
    except ImportError:
        return None
    pythoncom.CoInitialize()                              # por si se llama desde otro hilo (la pantalla)
    try:
        return win32com.client.GetActiveObject(nombre)
    except Exception:
        if not abrir_si_no_esta:
            return None
    try:
        return win32com.client.Dispatch(nombre)
    except Exception:
        return None


def _json(texto: str, tipo=dict):
    patron = r"\{.*\}" if tipo is dict else r"\[.*\]"
    m = re.search(patron, texto or "", re.S)
    try:
        valor = json.loads(m.group(0)) if m else None
    except ValueError:
        return None
    return valor if isinstance(valor, tipo) else None


def _pensar(sistema, pedido, max_tokens=2000):
    import estudio
    return estudio.pensar(sistema, pedido, max_tokens)


# ---------------------------------------------------------------- Word
def word_escribir(texto: str) -> str:
    texto = (texto or "").strip()
    if not texto:
        return "¿Qué escribo?"
    word = _programa("Word.Application", abrir_si_no_esta=True)
    if word is not None:
        word.Visible = True
        if word.Documents.Count == 0:
            word.Documents.Add()
        word.Selection.TypeText(texto)
        word.Selection.TypeParagraph()
        return "Listo, lo escribí en Word."
    from docx import Document                             # sin Word: se anota en un documento
    ruta = carpeta() / "Dictado.docx"
    doc = Document(str(ruta)) if ruta.exists() else Document()
    doc.add_paragraph(texto)
    try:
        doc.save(str(ruta))
    except PermissionError:
        return "El documento Dictado está abierto: ciérralo y vuelve a pedírmelo."
    return "Lo anoté en tu documento Dictado, en Documentos, carpeta Rojo."


def word_guardar(nombre: str = "") -> str:
    word = _programa("Word.Application")
    if word is None or word.Documents.Count == 0:
        return "No veo un documento de Word abierto."
    doc = word.ActiveDocument
    if doc.Path:
        doc.Save()
        return f"Guardé {doc.Name}."
    ruta = nombre_archivo(nombre or "Documento de Rojo", ".docx")
    doc.SaveAs2(str(ruta))
    return f"Lo guardé como {ruta.stem}, en Documentos, carpeta Rojo."


def documento_sobre(tema: str, con_apuntes=False) -> str:
    import estudio
    fuentes = ""
    if con_apuntes:
        trozos = estudio.buscar(tema, k=8, max_letras=9000)
        if not trozos:
            return estudio.sin_material()
        fuentes = "Usa SOLO estos apuntes y di al final de qué archivos sale:\n" + estudio._fuentes(trozos) + "\n\n"
    datos = _json(_pensar(
        "Escribes documentos claros y bien ordenados en español para un estudiante de medicina. "
        "Devuelve SOLO JSON válido.",
        f"{fuentes}Escribe un documento sobre «{tema}». Formato JSON: {{\"titulo\": texto, \"secciones\": "
        "[{\"titulo\": texto, \"parrafos\": [texto], \"puntos\": [texto]}]}}. Entre 3 y 6 secciones.", 3000))
    if not datos or not datos.get("secciones"):
        return "No pude armar el documento esta vez. Pídemelo otra vez, por favor."
    from docx import Document
    titulo = (datos.get("titulo") or tema).strip()
    doc = Document()
    doc.add_heading(titulo, 0)
    for seccion in datos["secciones"]:
        if seccion.get("titulo"):
            doc.add_heading(str(seccion["titulo"]), 1)
        for parrafo in seccion.get("parrafos") or []:
            doc.add_paragraph(str(parrafo))
        for punto in seccion.get("puntos") or []:
            doc.add_paragraph(str(punto), style="List Bullet")
    ruta = nombre_archivo(titulo, ".docx")
    doc.save(str(ruta))
    _abrir(ruta)
    return f"Listo, te armé el documento «{titulo}» y lo abrí. Está en Documentos, carpeta Rojo."


# ---------------------------------------------------------------- Excel
def tabla_sobre(pedido: str) -> str:
    datos = _json(_pensar(
        "Armas tablas de Excel claras en español. Devuelve SOLO JSON válido.",
        f"Arma una tabla para: «{pedido}». Formato JSON: {{\"titulo\": texto, \"columnas\": [texto], "
        "\"filas\": [[valor, ...]]}}. Si la persona la va a llenar ella misma, deja \"filas\" vacío. "
        "Números como números, sin unidades dentro del número.", 2500))
    columnas = [str(c) for c in (datos or {}).get("columnas") or [] if str(c).strip()]
    if not columnas:
        return "No pude armar la tabla esta vez. Pídemelo otra vez, por favor."
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    titulo = (datos.get("titulo") or pedido).strip()
    libro = Workbook()
    hoja = libro.active
    hoja.title = re.sub(r"[\\/?*\[\]:]", " ", titulo)[:31] or "Tabla"
    hoja.append(columnas)
    for fila in datos.get("filas") or []:
        if isinstance(fila, list):
            hoja.append(fila[: len(columnas)])
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F4E78")
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = hoja.dimensions
    for i, columna in enumerate(hoja.columns, 1):
        largo = max(len(str(c.value or "")) for c in columna)
        hoja.column_dimensions[columna[0].column_letter].width = min(45, max(12, largo + 2))
    ruta = nombre_archivo(titulo, ".xlsx")
    libro.save(str(ruta))
    poderes.guardar_config(ultima_tabla=str(ruta))
    _abrir(ruta)
    return (f"Listo, te armé la tabla «{titulo}» con {len(columnas)} columnas y la abrí. "
            "Para agregar filas, dime: anota en Excel, y lo que va.")


def _fila_para(texto: str, cabeceras):
    """Lo que dijiste -> una fila con un valor por columna (lo arma la IA)."""
    if not cabeceras:
        return [texto]
    lista = _json(_pensar(
        "Conviertes lo que dice la persona en UNA fila de una tabla. Devuelve SOLO una lista JSON con un valor por "
        "columna, en el mismo orden. Números como números. Si hay una columna de fecha y no dijo la fecha, usa la de "
        "hoy (AAAA-MM-DD). Si no hay dato para una columna, pon \"\".",
        f"Columnas: {json.dumps(cabeceras, ensure_ascii=False)}\nHoy: {datetime.date.today().isoformat()}\n"
        f"Lo que dijo: {texto}", 400), list)
    return (lista or [texto])[: len(cabeceras)]


def excel_anotar(texto: str) -> str:
    texto = (texto or "").strip()
    if not texto:
        return "¿Qué anoto?"
    excel = _programa("Excel.Application")
    if excel is not None and excel.Workbooks.Count > 0:
        hoja = excel.ActiveSheet
        cabeceras = []
        for c in range(1, 41):
            valor = hoja.Cells(1, c).Value
            if valor is None:
                break
            cabeceras.append(str(valor))
        fila = hoja.Cells(hoja.Rows.Count, 1).End(-4162).Row + 1   # -4162: xlUp (la última fila con datos)
        for i, valor in enumerate(_fila_para(texto, cabeceras), 1):
            hoja.Cells(fila, i).Value = valor
        return f"Anotado en la fila {fila} de {hoja.Name}."
    ruta = poderes.config().get("ultima_tabla")
    if not ruta or not Path(ruta).exists():
        return "Abre la hoja de Excel donde quieres anotar, o pídeme que arme una tabla."
    from openpyxl import load_workbook
    libro = load_workbook(ruta)
    hoja = libro.active
    cabeceras = [str(c.value) for c in hoja[1] if c.value is not None]
    hoja.append(_fila_para(texto, cabeceras))
    try:
        libro.save(ruta)
    except PermissionError:
        return "Esa tabla está abierta en otro programa: ciérralo o ábrela en Excel y vuelve a pedírmelo."
    return f"Anotado en {Path(ruta).stem}."


# ---------------------------------------------------------------- frases
def preguntar(t: str, texto: str):
    """Frase limpia (sin tildes) y la original. Devuelve la respuesta, o None si no es de Word o Excel."""
    import unicodedata
    original = unicodedata.normalize("NFC", texto)
    alineado = poderes.alinear(original)
    m = re.search(r"\b(escribe|dicta|anota|pon)\s+(en|al)\s+(el\s+)?word\s*:?\s*(?P<txt>\S.*)$", alineado)
    if m:
        return word_escribir(original[m.start("txt"):].strip())
    m = re.search(r"\bguarda(r)?\s+(el\s+)?(documento|word|archivo de word)(\s+como\s+(?P<n>\S.*?))?\W*$", alineado)
    if m:
        return word_guardar(original[m.start("n"):m.end("n")].strip() if m.group("n") else "")
    m = re.search(r"\b(haz|hazme|arma|armame|crea|creame|escribe|escribeme|redacta|redactame)\s+(un\s+)?"
                  r"(documento|word|informe|ensayo|resumen en word)\s+(en word\s+)?(sobre|de|del)\s+(?P<tema>\S.*)$", alineado)
    if m:
        tema = original[m.start("tema"):].strip().rstrip(".!?")
        tema = re.sub(r"\s+(con|según|segun|usando)\s+(mis\s+)?(apuntes|pdfs?)$", "", tema, flags=re.IGNORECASE).strip()
        return documento_sobre(tema, con_apuntes=bool(re.search(r"\b(apuntes|pdfs?)\b", t)))
    m = re.search(r"\b(haz|hazme|arma|armame|crea|creame)\s+(una\s+)?(tabla|hoja|planilla|excel)\s+(en excel\s+)?"
                  r"(de|para|con|sobre)\s+(?P<pedido>\S.*)$", alineado)
    if m:
        return tabla_sobre(original[m.start("pedido"):].strip().rstrip(".!?"))
    m = re.search(r"\b(anota|agrega|pon|registra)\s+(en\s+(el\s+)?excel|en la tabla|a la tabla|en la hoja)\s*:?\s*"
                  r"(?P<txt>\S.*)$", alineado)
    if m:
        return excel_anotar(original[m.start("txt"):].strip())
    return None
