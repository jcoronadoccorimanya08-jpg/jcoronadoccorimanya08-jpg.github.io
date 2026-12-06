"""
Pruebas automáticas de Rojo. Corren sin micrófono, sin parlante, sin internet y sin Windows:
todo lo de afuera se simula. Se corren en una copia temporal, así no ensucian esta carpeta.

    python pruebas.py

Antes de publicar una versión nueva: todas tienen que pasar.
"""

import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.request
from pathlib import Path

AQUI = Path(__file__).parent

if not os.environ.get("ROJO_PRUEBA"):
    copia = Path(tempfile.mkdtemp(prefix="rojo-prueba-"))
    for f in AQUI.iterdir():
        if f.suffix in (".py", ".html", ".bat", ".ico", ".txt", ".md", ".gs") or f.name in ("VERSION", "ARCHIVOS"):
            if not f.name.startswith(("clave_", "config", "memoria", "apps.json", "rojo")):
                shutil.copy(f, copia / f.name)
    entorno = {**os.environ, "ROJO_PRUEBA": "1", "ROJO_ORIGEN": str(AQUI)}
    codigo = subprocess.run([sys.executable, str(copia / "pruebas.py")], env=entorno, cwd=copia).returncode
    shutil.rmtree(copia, ignore_errors=True)
    sys.exit(codigo)

# ---------------------------------------------------------------- dentro de la copia
sys.modules["sounddevice"] = types.ModuleType("sounddevice")      # sin micrófono ni parlante
import numpy as np  # noqa: E402

import apps  # noqa: E402
import gratis  # noqa: E402
import jarvis  # noqa: E402
import poderes  # noqa: E402

PRUEBAS = []
CERRAR_REAL = poderes.cerrar          # una prueba lo reemplaza; la de «stop» usa el de verdad


def prueba(f):
    PRUEBAS.append(f)
    return f


def limpiar_config():
    for f in ("config.json", "apps.json", "memoria.json", "clave_groq.txt", "clave_claude.txt"):
        (Path(jarvis.CARPETA) / f).unlink(missing_ok=True)


# ---------------------------------------------------------------- poderes
@prueba
def ordenes_de_la_laptop_llegan_a_su_poder():
    hechos = []
    poderes.EN_WINDOWS = True
    poderes.tecla = lambda n, veces=1: hechos.append(("tecla", n)) or True
    poderes.tecla_combinada = lambda *c: hechos.append(("combinada", c)) or True
    poderes.abrir_url = lambda u, ventana_nueva=False, titulo=None: hechos.append(("url", u))
    poderes.abrir_aparte = lambda u, t: hechos.append(("aparte", t))
    poderes.primer_video = lambda q: "abcdefghijk"
    poderes.cerrar = lambda q: hechos.append(("cerrar", q)) or "Listo, cerrado."
    os.startfile = lambda p: hechos.append(("carpeta", p))
    casos = {
        "Pon música de Los Abuelos de la Nada": ("aparte", "YouTube Music"),
        "Sube el volumen": ("tecla", "subir"),
        "bájale al volumen": ("tecla", "bajar"),
        "Pausa la música": ("tecla", "pausa"),
        "siguiente canción": ("tecla", "siguiente"),
        "Minimiza todas las ventanas": ("combinada", (0x5B, 0x44)),
        "muéstrame el escritorio": ("combinada", (0x5B, 0x44)),
        "Toma una captura de pantalla": ("combinada", (0x5B, 0x2C)),
        "Ciérralo": ("cerrar", ""),
        "Cierra la pestaña": ("cerrar", "la pestana"),
        "Abre Focus Flow": ("url", "https://jcoronadoccorimanya08-jpg.github.io"),
        "Busca recetas de pollo en YouTube": ("url", "https://www.youtube.com/results?search_query"),
    }
    for frase, esperado in casos.items():
        hechos.clear()
        respuesta = poderes.ejecutar(frase)
        assert respuesta, f"«{frase}» no hizo nada"
        assert hechos and hechos[0][0] == esperado[0] and str(esperado[1]) in str(hechos[0][1]), \
            f"«{frase}» -> {hechos}"
    for frase in ("Hola, ¿qué tal?", "Explícame la anemia ferropénica", "pon un recordatorio"):
        assert poderes.ejecutar(frase) is None, f"«{frase}» no debía ser una orden"


@prueba
def recordatorios_entienden_tiempos():
    poderes.threading.Timer = lambda s, f: types.SimpleNamespace(start=lambda: None)
    assert "20 minutos" in poderes.ejecutar("Recuérdame en 20 minutos sacar la ropa")
    assert "30 minutos" in poderes.ejecutar("Recuérdame en media hora llamar a mi mamá")


@prueba
def clima_corto_y_pronostico_si_lo_pides():
    horas = [f"2026-11-30T{h:02d}:00" for h in range(24)] + [f"2026-12-01T{h:02d}:00" for h in range(24)]

    def leer(u, timeout=10):
        if "aviationweather" in u:
            return json.dumps([{"temp": 26, "wxString": None, "clouds": [{"cover": "SCT"}]}]).encode()
        if "geocoding" in u:
            return json.dumps({"results": [{"name": "Cochabamba", "latitude": -17.4, "longitude": -66.2}]}).encode()
        return json.dumps({"current": {"time": "2026-11-30T13:45", "temperature_2m": 24.0, "precipitation": 0,
                                       "cloud_cover": 40},
                           "hourly": {"time": horas, "temperature_2m": [22] * 48,
                                      "precipitation_probability": [5] * 16 + [70] + [10] * 31},
                           "daily": {"temperature_2m_max": [27, 26], "temperature_2m_min": [14, 13],
                                     "precipitation_probability_max": [80, 20]}}).encode()
    poderes.leer_url = leer
    corto = poderes.clima("Cochabamba", rango=False)
    assert corto == "En Cochabamba hay 26 grados, parcialmente nublado, sin lluvia.", corto
    largo = poderes.clima("Cochabamba", detalle=True)
    assert "Podría llover desde las 4 de la tarde" in largo and "Mañana" in largo, largo


@prueba
def horas_habladas():
    assert poderes.hora_hablada("18:45") == "6:45 de la tarde"
    assert poderes.hora_hablada("07:00") == "7 de la mañana"
    assert poderes.hora_hablada("21:10") == "9:10 de la noche"


@prueba
def agenda_por_dia_y_semana():
    zona = datetime.datetime.now().astimezone().tzinfo
    hoy = datetime.date.today()
    miercoles = hoy + datetime.timedelta(days=(2 - hoy.weekday()) % 7)
    inicio = datetime.datetime.combine(miercoles, datetime.time(20, 15), zona)
    eventos = [(miercoles, "20:15", "Práctico FINAL – Hematología", inicio)]
    poderes.eventos_entre = lambda desde, dias=1: [e for e in eventos
                                                    if desde <= e[0] < desde + datetime.timedelta(days=dias)]
    r = poderes.ejecutar("¿Qué tengo el miércoles?")
    assert "8:15 de la noche" in r and "Hematología" in r, r


@prueba
def aviso_antes_de_un_evento_una_sola_vez():
    limpiar_config()
    poderes.guardar_config(nombre="señor")
    en_28 = datetime.datetime.now().astimezone() + datetime.timedelta(minutes=28)
    poderes.eventos_entre = lambda desde, dias=1: [(en_28.date(), en_28.strftime("%H:%M"), "Práctico", en_28)]
    dichos = []
    poderes.AVISAR = dichos.append
    vueltas = [0]
    import time as reloj
    original = reloj.sleep

    def dormir(_):
        vueltas[0] += 1
        if vueltas[0] >= 2:
            raise KeyboardInterrupt
    reloj.sleep = dormir
    try:
        poderes.vigilar_agenda()
    except KeyboardInterrupt:
        pass
    finally:
        reloj.sleep = original
    assert len(dichos) == 1 and dichos[0].startswith("Señor, en 28 minutos tienes Práctico"), dichos


@prueba
def saludo_corto():
    limpiar_config()
    poderes.guardar_config(nombre="señor")
    poderes.clima = lambda lugar, detalle=False, rango=True: "En Cochabamba hay 26 grados, nublado, sin lluvia."
    s = poderes.saludo()
    assert s.startswith(("Buenos días, señor.", "Buenas tardes, señor.", "Buenas noches, señor.")), s
    assert s.endswith("¿Qué vamos a avanzar hoy?") and "entre" not in s, s


@prueba
def avisos_de_agenda_no_se_saltan():
    assert poderes.aviso_que_toca(29.5, [30, 10], set()) == 30
    assert poderes.aviso_que_toca(29.5, [30, 10], {30, 10}) is None
    assert poderes.aviso_que_toca(8, [30, 10], set()) == 10          # se pasó el de 30: avisa con el de 10
    assert poderes.aviso_que_toca(45, [30, 10], set()) is None
    assert poderes.aviso_que_toca(-2, [30, 10], set()) is None       # ya empezó


@prueba
def whatsapp_deja_el_mensaje_listo_y_solo_envia_si_lo_confirmas():
    limpiar_config()
    poderes.EN_WINDOWS = True
    abiertos = []
    os.startfile = lambda u: abiertos.append(u)
    assert poderes.normalizar_numero("71234567") == "+59171234567"
    assert poderes.normalizar_numero("987 654 321") == "+51987654321"
    assert poderes.normalizar_numero("+51 987654321") == "+51987654321"
    assert poderes.normalizar_numero("123") is None
    r = poderes.ejecutar("Guarda el número de mi mamá: 71234567")
    assert "guardé a Mamá" in r, r
    r = poderes.ejecutar("Rojo, mándale a mi mamá que ya salí de la U, llego en 20 minutos.")
    assert "¿Lo envío?" in r and "«Ya salí de la U, llego en 20 minutos»" in r, r
    url = abiertos[-1]
    assert url.startswith("whatsapp://send?phone=59171234567&text=") and "sal%C3%AD" in url, url
    r = poderes.ejecutar("Dile a mamita que compre pan")          # parecido a «mamá»: lo encuentra
    assert "para Mamá" in r, r
    r = poderes.ejecutar("mándale a Pedro que mañana no hay clases")
    assert "No tengo guardado el número de Pedro" in r and abiertos[-1].startswith("whatsapp://send?text="), r
    assert poderes.numero_legible("+59171234567") == "+591 7123 4567"
    assert poderes.numero_legible("+51987654321") == "+51 987 654 321"
    # «envíalo»: solo aprieta Enter si la ventana de WhatsApp quedó al frente
    teclas = []
    poderes.tecla_combinada = lambda *c: teclas.append(c) or True
    poderes.ventanas = lambda: [(7, "WhatsApp"), (2, "Rojo")]
    import ctypes
    ctypes.windll = types.SimpleNamespace(user32=types.SimpleNamespace(SetForegroundWindow=lambda h: True,
                                                                       GetForegroundWindow=lambda: 7))
    poderes.ejecutar("mándale a mi mamá que ya llegué")
    assert poderes.ejecutar("Envíalo") .startswith("Enviado") and (0x0D,) in teclas
    assert "No tengo ningún mensaje listo" in poderes.ejecutar("envíalo")     # no se envía dos veces


def pdf_con_texto(lineas):
    """Un PDF chiquito y real, con texto (para probar sin archivos de la persona)."""
    contenido = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({l}) Tj T*" for l in lineas) + " ET"
    objetos = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(contenido)} >>\nstream\n{contenido}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    salida, posiciones = "%PDF-1.4\n", []
    for i, o in enumerate(objetos, 1):
        posiciones.append(len(salida.encode("latin-1")))
        salida += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(salida.encode("latin-1"))
    salida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n" + "".join(f"{x:010d} 00000 n \n" for x in posiciones)
    salida += f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    return salida.encode("latin-1")


@prueba
def estudiar_con_tus_pdfs():
    import estudio
    limpiar_config()
    carpeta = Path(tempfile.mkdtemp())
    (carpeta / "Hematologia.pdf").write_bytes(pdf_con_texto([
        "Anemia ferropenica: es la anemia por falta de hierro.", "El dato clave es la ferritina baja.",
        "Tratamiento: sulfato ferroso oral por tres meses."]))
    (carpeta / "Neumologia.txt").write_text("La neumonia atipica la causa Mycoplasma pneumoniae y se trata con "
                                            "azitromicina. La tos es seca.", encoding="utf-8")
    from pypdf import PdfWriter
    escrito = PdfWriter()
    escrito.add_blank_page(612, 792)
    with open(carpeta / "Escaneado.pdf", "wb") as f:
        escrito.write(f)
    poderes.guardar_config(carpetas_estudio=[str(carpeta)])
    estudio.INDICE.unlink(missing_ok=True)
    estudio._cache["firma"] = None
    leidos = []
    todo = estudio.indice(avisar=leidos.append)
    assert len(leidos) == 3 and len(todo) == 3, leidos
    leidos.clear()
    estudio.indice(avisar=leidos.append)
    assert leidos == [], "no debe releer lo que no cambió"
    assert "no puedo leer Escaneado" in estudio.listar(), estudio.listar()
    trozos = estudio.buscar("ferritina en la anemia")
    assert trozos and trozos[0][0] == "Hematologia" and trozos[0][1] == 1, trozos
    assert estudio.buscar("neumonia atipica tratamiento")[0][0] == "Neumologia"

    pedidos = []

    def pensar(sistema, pedido, max_tokens=900):
        pedidos.append(pedido)
        if "JSON" in sistema:
            return 'Aquí van: [{"p": "¿Qué dato confirma la anemia ferropénica?", "r": "La ferritina baja.", "f": "Hematologia p1"},' \
                   ' {"p": "¿Cuánto dura el tratamiento?", "r": "Tres meses.", "f": "Hematologia p1"}]'
        if "Compara la respuesta" in sistema:
            return "Correcto, es la ferritina baja." if "ferritina" in pedido.lower().split("respuesta del alumno")[1] \
                else "Incorrecto: son tres meses."
        return "La ferritina baja confirma la anemia ferropénica, según Hematología, página 1."
    estudio.pensar = pensar
    r = poderes.ejecutar("Explícame la anemia ferropénica según mis apuntes")
    assert "Hematología, página 1" in r and "[Hematologia, página 1]" in pedidos[-1], (r, pedidos[-1][:200])
    r = poderes.ejecutar("Hazme 2 preguntas de anemia")
    assert r.startswith("Listo: 2 preguntas de anemia") and "Pregunta 1:" in r, r
    cerebro = jarvis.Cerebro()
    r = cerebro.responder("la ferritina baja")
    assert r.startswith("Correcto") and "Pregunta 2:" in r, r
    r = cerebro.responder("un mes")
    assert r.startswith("Incorrecto") and "Terminamos: 1 de 2" in r and not estudio.QUIZ["activo"], r
    poderes.ejecutar("Tómame un examen de neumonía")
    assert estudio.QUIZ["activo"]
    assert "Terminamos: 0 de 1" in cerebro.responder("termina el examen") and not estudio.QUIZ["activo"]
    r = poderes.ejecutar("Resume el PDF de hematología")
    assert pedidos[-1].startswith("Archivo: Hematologia"), pedidos[-1][:80]
    shutil.rmtree(carpeta, ignore_errors=True)


@prueba
def word_y_excel_por_voz():
    import oficina
    import estudio
    limpiar_config()
    docs = Path(tempfile.mkdtemp())
    poderes.documentos = lambda: docs
    poderes.EN_WINDOWS = False                       # sin Office: se usan archivos (python-docx / openpyxl)
    pedidos = []

    def pensar(sistema, pedido, max_tokens=900):
        pedidos.append(pedido)
        if "documentos claros" in sistema:
            return ('{"titulo": "Anemia ferropénica", "secciones": [{"titulo": "Qué es", "parrafos": ["Falta de hierro."], '
                    '"puntos": ["Ferritina baja", "Microcitosis"]}, {"titulo": "Tratamiento", "parrafos": ["Hierro oral."]}]}')
        if "tablas de Excel" in sistema:
            return '{"titulo": "Mis gastos de la semana", "columnas": ["Fecha", "Detalle", "Monto (Bs)"], "filas": []}'
        if "UNA fila" in sistema:
            return '["2026-11-30", "Pasaje", 5]'
        return ""
    estudio.pensar = pensar
    r = poderes.ejecutar("Rojo, hazme un documento sobre la anemia ferropénica.")
    assert "«Anemia ferropénica»" in r, r
    from docx import Document
    doc = Document(str(docs / "Rojo" / "Anemia ferropénica.docx"))
    textos = [(p.style.name, p.text) for p in doc.paragraphs]
    assert ("Title", "Anemia ferropénica") in textos and ("Heading 1", "Tratamiento") in textos, textos
    assert ("List Bullet", "Ferritina baja") in textos, textos
    assert "sobre «la anemia ferropénica»" in pedidos[-1], pedidos[-1][:120]
    r = poderes.ejecutar("Escribe en Word: Hoy aprendí la tríada de Virchow.")
    assert "Dictado" in r and Document(str(docs / "Rojo" / "Dictado.docx")).paragraphs[-1].text == \
        "Hoy aprendí la tríada de Virchow.", r
    r = poderes.ejecutar("Arma una tabla de mis gastos de la semana")
    assert "«Mis gastos de la semana»" in r and "3 columnas" in r, r
    r = poderes.ejecutar("Anota en Excel: 5 bolivianos de pasaje")
    assert r == "Anotado en Mis gastos de la semana.", r
    from openpyxl import load_workbook
    hoja = load_workbook(str(docs / "Rojo" / "Mis gastos de la semana.xlsx")).active
    assert [c.value for c in hoja[1]] == ["Fecha", "Detalle", "Monto (Bs)"]
    assert [c.value for c in hoja[2]] == ["2026-11-30", "Pasaje", 5]
    assert hoja.freeze_panes == "A2" and hoja["A1"].font.bold
    poderes.documentos = lambda: Path.home() / "Documents"
    shutil.rmtree(docs, ignore_errors=True)


# ---------------------------------------------------------------- oído y voz
@prueba
def filtro_de_ruido():
    for t in ("[Música]", "♪ ♪", "¡Gracias por ver el video!", "a"):
        assert jarvis.es_ruido(t), t
    for t in ("pon música", "Rojo, ¿qué hora es?", "Gracias"):
        assert not jarvis.es_ruido(t), t


@prueba
def despierta_solo_con_su_nombre_al_comienzo():
    F = jarvis.FRECUENCIA
    casos = [("Hola, hola.", "", 1.0, None), ("Roja, ¿qué hora es?", "Rojo, ¿qué hora es?", 2.0, "qué hora es"),
             ("Rojo.", "", 0.8, ""), ("Oye rojo pon música", "Oye Rojo, pon música de Los Abuelos de la Nada.", 3.5,
                                       "pon música de Los Abuelos de la Nada"),
             ("la camisa es roja y bonita", "", 3.0, None)]
    for rapido, completo, segundos, esperado in casos:
        oido = types.SimpleNamespace(texto=lambda a, rapido=False, r=rapido, c=completo: r if rapido else c)
        act = jarvis.Activacion(oido)
        if esperado is None:
            assert act._tiene_nombre(rapido) is None, rapido
            continue
        act._frase = lambda b, s=segundos: np.zeros(int(F * s), dtype=np.float32)
        assert act.esperar() == esperado, rapido


@prueba
def voz_por_frases_en_orden():
    frases = jarvis.trocear("La anemia ferropénica es la falta de hierro. Se produce por pérdidas de sangre, "
                            "poca ingesta o mala absorción. Los síntomas son cansancio y palidez.")
    assert len(frases) >= 2 and frases[0].startswith("La anemia"), frases
    assert jarvis.trocear("Son las 4:30.") == ["Son las 4:30."]
    v = jarvis.Voz.__new__(jarvis.Voz)
    sonado = []
    v.sd = types.SimpleNamespace(play=lambda a, r: sonado.append(a), wait=lambda: None)
    v._sintetizar = lambda t: (t, 24000)
    v.decir("Primera frase bastante larga para salir sola. Segunda frase. Tercera frase.")
    assert "".join(sonado).replace(" ", "") == "Primerafrasebastantelargaparasalirsola.Segundafrase.Tercerafrase.", sonado


# ---------------------------------------------------------------- Groq
@prueba
def transcripcion_en_groq_y_respaldos():
    limpiar_config()
    (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_prueba", encoding="utf-8")
    import email
    from http.server import BaseHTTPRequestHandler, HTTPServer
    vistos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            cuerpo = self.rfile.read(int(self.headers["Content-Length"]))
            msg = email.message_from_bytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + cuerpo)
            partes = {p.get_param("name", header="content-disposition"): p for p in msg.get_payload()}
            vistos.append(partes["model"].get_payload())
            if len(vistos) == 1:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"text": " Rojo, ¿qué hora es? "}).encode())
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url_original = gratis.URL
    gratis.URL = f"http://127.0.0.1:{srv.server_port}"
    try:
        assert gratis.transcribir(np.zeros(16000, dtype=np.float32)) == "Rojo, ¿qué hora es?"
        assert vistos == ["whisper-large-v3-turbo", "whisper-large-v3"], vistos
    finally:
        gratis.URL = url_original
        srv.shutdown()


@prueba
def cerebro_groq_usa_herramientas_y_piensa_corto():
    limpiar_config()
    (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_prueba", encoding="utf-8")
    pedidos = []
    respuestas = [
        {"choices": [{"message": {"content": None, "tool_calls": [{"id": "1", "type": "function", "function": {
            "name": "controlar_pc", "arguments": json.dumps({"accion": "minimizar_todo"})}}]}}]},
        {"choices": [{"message": {"content": "Listo, minimicé todo."}}]},
    ]
    gratis.pedir = lambda ruta, cuerpo=None, clave=None: (pedidos.append(cuerpo), respuestas.pop(0))[1]
    poderes.controlar_pc = lambda accion: f"hecho {accion}"
    g = gratis.Gratis("Eres Rojo.", lambda: [], str, str)
    assert g.responder("esconde todo de la pantalla porfa") == "Listo, minimicé todo."
    assert pedidos[0].get("reasoning_effort") == "low"
    assert any(t["function"]["name"] == "mis_apps" for t in pedidos[0]["tools"])


@prueba
def sin_nube_ni_cerebro_local_avisa_en_vez_de_colgarse():
    limpiar_config()
    c = jarvis.Cerebro()
    c.nube = types.SimpleNamespace(responder=lambda t: (_ for _ in ()).throw(OSError("sin internet")), mensajes=[])
    c.local_listo = False
    r = c.responder("Explícame la neumonía")
    assert "nube" in r and "internet" in r, r


# ---------------------------------------------------------------- apps y servidor
@prueba
def resumenes_de_tus_apps():
    limpiar_config()
    hoy = datetime.date.today().isoformat()
    apps.guardar(json.dumps({"v": 1, "app": "bitacora", "today": hoy, "streak": 9, "best": 14, "todayPct": 50,
                             "todayDone": False, "nextStep": 5, "nextKind": "premio",
                             "habits": [{"s": 3, "p": 80, "t": 1}]}))
    apps.guardar(json.dumps({"v": 1, "app": "midiario", "today": hoy, "streak": 21, "closedPct": None,
                             "moods": [{"d": hoy, "m": 4}]}))
    apps.guardar(json.dumps({"v": 1, "app": "billeflash", "today": hoy, "discreet": True, "spent": None,
                             "usePct": 44, "nextIn": 6}))
    b = apps.preguntar("como va bitacora")
    assert "9 días de racha" in b and "premio" in b, b
    d = apps.preguntar("como va mi diario racha")
    assert "todavía no escribiste" in d and "ánimo" not in d, d          # nunca el ánimo ni el texto
    m = apps.preguntar("cuanto gaste hoy")
    assert "44 por ciento" in m and "bolivianos" not in m, m             # modo discreto: sin montos
    assert not apps.guardar('{"v":1,"app":"otra"}') and not apps.guardar("no es json")
    hora = [a for a in apps.conectadas() if a["app"] == "Bitácora"][0]["hora"]
    assert hora, apps.conectadas()


@prueba
def servidor_solo_obedece_a_su_pantalla_y_a_tus_apps():
    limpiar_config()
    jarvis.abrir_ventana = lambda u: None
    preguntas = []
    cerebro = types.SimpleNamespace(responder=lambda t: preguntas.append(t) or "ok")
    voz = types.SimpleNamespace(nombre="Alex", decir=lambda t: None)
    jarvis.servir_pantalla(cerebro, voz, threading.Event(), threading.Lock(), abrir=False)

    def post(ruta, cuerpo, origen):
        r = urllib.request.Request("http://127.0.0.1:8765" + ruta, data=cuerpo.encode(), method="POST",
                                   headers={"Origin": origen, "Content-Type": "text/plain"})
        try:
            return urllib.request.urlopen(r, timeout=5).status
        except urllib.error.HTTPError as e:
            return e.code
    hoy = datetime.date.today().isoformat()
    dato = json.dumps({"v": 1, "app": "focusflow", "today": hoy, "streak": 4, "focusMin": 50, "focusGoal": 120})
    assert post("/apps", dato, apps.ORIGEN_APPS) == 204
    assert post("/apps", dato, "https://malo.com") == 403
    assert post("/preguntar", json.dumps({"texto": "apaga la laptop"}), "https://malo.com") == 403
    assert post("/preguntar", json.dumps({"texto": "hola"}), jarvis.PROPIA) == 200
    time.sleep(0.3)
    assert preguntas == ["hola"], preguntas
    estado = json.loads(urllib.request.urlopen(jarvis.PROPIA + "/estado", timeout=5).read())
    assert any(a["app"] == "Focus Flow" and a["hora"] for a in estado["apps"]), estado["apps"]
    assert jarvis.rojo_ya_abierto()


@prueba
def conectar_mis_apps():
    limpiar_config()
    hoy = datetime.date.today().isoformat()
    dato = json.dumps({"v": 1, "app": "valq", "today": hoy, "streak": 5})
    assert apps.guardar(dato) == "nuevo" and apps.guardar(dato) == "igual"     # el aviso de cada minuto
    abiertas = []
    poderes.abrir_url = lambda u, ventana_nueva=False, titulo=None: abiertas.append(u)
    r = poderes.ejecutar("Rojo, conecta mis apps")
    assert abiertas == [apps.PAGINA_CONECTAR] and "Permitir" in r, (abiertas, r)
    limpiar_config()
    abiertas.clear()
    r = poderes.ejecutar("¿Cómo van mis apps?")
    assert r.startswith("Todavía no recibí nada") and abiertas == [apps.PAGINA_CONECTAR], (r, abiertas)

    def post(ruta, origen):
        req = urllib.request.Request("http://127.0.0.1:8765" + ruta, data=b"hola", method="POST",
                                     headers={"Origin": origen, "Content-Type": "text/plain"})
        try:
            respuesta = urllib.request.urlopen(req, timeout=5)
            return respuesta.status, respuesta.headers.get("Access-Control-Allow-Origin")
        except urllib.error.HTTPError as e:
            return e.code, None
    assert post("/hola", apps.ORIGEN_APPS) == (204, apps.ORIGEN_APPS)   # la página puede leer la respuesta
    abiertas.clear()
    req = urllib.request.Request("http://127.0.0.1:8765/conectar", data=b"{}", method="POST",
                                 headers={"Origin": jarvis.PROPIA})
    assert urllib.request.urlopen(req, timeout=5).status == 200 and abiertas == [apps.PAGINA_CONECTAR], abiertas
    assert post("/conectar", "https://malo.com")[0] == 403
    assert post("/hola", "https://malo.com")[0] == 403
    assert jarvis.ESTADO.get("permiso_apps") is True


# ---------------------------------------------------------------- actualizador
@prueba
def actualizador_todo_o_nada_y_sin_tocar_lo_tuyo():
    import actualizar
    carpeta = Path(tempfile.mkdtemp())
    actualizar.CARPETA = carpeta
    (carpeta / "VERSION").write_text("21")
    (carpeta / "jarvis.py").write_text("viejo")
    (carpeta / "jarvis.bat").write_text("bat viejo")
    (carpeta / "config.json").write_text('{"mio": true}')
    (carpeta / "requirements.txt").write_text("numpy\n")
    remoto = {"VERSION": b"22", "ARCHIVOS": b"jarvis.py\njarvis.bat\nconfig.json\nrequirements.txt\n",
              "jarvis.py": b"nuevo", "jarvis.bat": b"bat nuevo", "config.json": b"{}", "requirements.txt": b"numpy\n"}

    def leer(url, timeout=8):
        if "api.github.com" in url:
            return json.dumps({"sha": "abc123"}).encode()
        nombre = url.rsplit("/", 1)[1]
        if nombre not in remoto:
            raise OSError("404")
        return remoto[nombre]
    actualizar.leer = leer
    assert actualizar.actualizar()
    assert (carpeta / "jarvis.py").read_text() == "nuevo"
    assert (carpeta / "jarvis.bat").read_text() == "bat viejo"                  # el .bat se cambia al abrirse
    assert (carpeta / "jarvis.bat.nuevo").read_text() == "bat nuevo"
    assert (carpeta / "config.json").read_text() == '{"mio": true}'             # lo tuyo no se toca
    assert (carpeta / "VERSION").read_text() == "22"
    assert not actualizar.actualizar()                                         # ya está al día
    remoto.update(VERSION=b"23", ARCHIVOS=b"otro.bat\n", **{"otro.bat": b"bat que no existia"})
    assert actualizar.actualizar()
    assert (carpeta / "otro.bat").read_text() == "bat que no existia"          # un .bat nuevo va directo
    remoto["VERSION"] = b"22"
    (carpeta / "VERSION").write_text("22")
    remoto.update(VERSION=b"23", ARCHIVOS=b"jarvis.py\nnoexiste.py\n")
    (carpeta / "jarvis.py").write_text("intacto")
    assert not actualizar.actualizar()                                         # falla uno: no cambia nada
    assert (carpeta / "jarvis.py").read_text() == "intacto" and (carpeta / "VERSION").read_text() == "22"
    shutil.rmtree(carpeta, ignore_errors=True)


@prueba
def lista_de_archivos_y_version_al_dia():
    origen = Path(os.environ["ROJO_ORIGEN"])
    assert (origen / "VERSION").read_text().strip().isdigit()
    lista = set((origen / "ARCHIVOS").read_text().split())
    try:
        seguidos = subprocess.run(["git", "ls-files", "."], cwd=origen, capture_output=True, text=True).stdout.split()
    except OSError:
        return
    if not seguidos:
        return
    seguidos = set(seguidos) - {".gitignore", "VERSION", "pruebas.py", "pruebas_puente.js", "pruebas_movil.js"}
    nuevos = {f.name for f in origen.iterdir() if f.is_file()} & (lista | seguidos)
    assert lista >= seguidos, f"Faltan en ARCHIVOS: {seguidos - lista}"
    assert lista <= nuevos | {"ARCHIVOS"}, f"ARCHIVOS nombra archivos que no existen: {lista - nuevos}"


# ---------------------------------------------------------------- puente de Google
import puente as _puente  # noqa: E402
PROBAR_REAL = _puente.probar
EVENTOS_ENTRE_REAL = poderes.eventos_entre        # otras pruebas los reemplazan: aquí se usan los de verdad
CREAR_EVENTO_REAL = poderes.crear_evento


class PuenteFalso:
    """Lo que hace puente.gs, simulado en memoria (el puente de verdad se prueba con: node pruebas_puente.js)."""

    def __init__(self, clave="k" * 43):
        self.eventos, self.hecho, self.siguiente, self.clave, self.contactos = [], [], 1, clave, {}
        self.ordenes = []

    def agregar(self, titulo, inicio, todo_el_dia=False, id_=None):
        ev = {"id": id_ or f"ev{self.siguiente}", "titulo": titulo, "inicio": inicio.isoformat(),
              "fin": (inicio + datetime.timedelta(hours=1)).isoformat(), "todo_el_dia": todo_el_dia}
        if todo_el_dia:
            ev["fecha"] = inicio.date().isoformat()
        self.siguiente += 1
        self.eventos.append(ev)
        return ev

    def __call__(self, url, cuerpo, timeout=30):
        a = cuerpo["accion"]
        if a == "configurar":
            self.hecho.append(("configurar", cuerpo["clave_nueva"], cuerpo.get("groq")))
            self.clave = cuerpo["clave_nueva"]
            return {"ok": True}
        if cuerpo.get("clave") != self.clave:
            return {"ok": False, "error": "Clave incorrecta."}
        self.hecho.append((a, {k: v for k, v in cuerpo.items() if k not in ("accion", "clave")}))
        ahora = datetime.datetime.now().astimezone()
        desde = datetime.datetime.fromisoformat(cuerpo["desde"]) if cuerpo.get("desde") else ahora - datetime.timedelta(hours=1)
        hasta = datetime.datetime.fromisoformat(cuerpo["hasta"]) if cuerpo.get("hasta") else \
            desde + datetime.timedelta(days=cuerpo.get("dias", 120))
        dentro = sorted((e for e in self.eventos if desde <= datetime.datetime.fromisoformat(e["inicio"]) < hasta),
                        key=lambda e: datetime.datetime.fromisoformat(e["inicio"]))
        if a == "hola":
            return {"ok": True, "version": 1}
        if a == "orden_tomar":
            lista, self.ordenes = self.ordenes, []
            return {"ok": True, "ordenes": lista}
        if a == "orden_responder":
            return {"ok": True}
        if a == "contactos":
            if cuerpo.get("guardar") is not None:
                self.contactos = dict(cuerpo["guardar"])
            return {"ok": True, "contactos": dict(self.contactos)}
        if a == "agenda":
            return {"ok": True, "eventos": dentro}
        if a == "buscar_evento":
            palabras = [p for p in poderes.limpiar(cuerpo["buscar"]).split() if len(p) > 2]
            puntos = [(sum(p in poderes.limpiar(e["titulo"]) for p in palabras), e) for e in dentro]
            mejor = max([n for n, _ in puntos], default=0)
            lista = [e for n, e in puntos if n and n == mejor]
            return {"ok": True, "evento": lista[0], "eventos": lista[:5]} if lista else \
                {"ok": False, "error": "No encontré ese evento."}
        if a in ("borrar_evento", "mover_evento"):
            ev = next((e for e in self.eventos if e["id"] == cuerpo["id"] and e["inicio"] == cuerpo["en"]), None)
            if not ev:
                return {"ok": False, "error": "Ese evento ya cambió o ya no está."}
            if a == "borrar_evento":
                self.eventos.remove(ev)
            else:
                ev["inicio"] = cuerpo["inicio"]
            return {"ok": True, "evento": ev}
        if a == "crear_evento":
            ev = self.agregar(cuerpo["titulo"], datetime.datetime.fromisoformat(cuerpo["inicio"]),
                              cuerpo.get("todo_el_dia", False))
            return {"ok": True, "evento": ev}
        if a == "correos":
            return {"ok": True, "correos": [
                {"de": '"UNITEPC" <avisos@u.edu>', "asunto": "Suspensión de clases", "resumen": "Mañana no hay clases."},
                {"de": "Banco <x@banco.com>", "asunto": "Tu extracto", "resumen": "Adjuntamos tu extracto."},
            ][: cuerpo.get("max", 5)]}
        return {"ok": False, "error": f"No conozco «{a}»."}


def con_puente(falso):
    import puente
    puente.probar = lambda url: ""                  # sin internet en las pruebas: la dirección «responde bien»
    limpiar_config()
    poderes.guardar_config(puente={"url": "https://script.google.com/macros/s/x/exec", "clave": falso.clave})
    poderes.eventos_entre, poderes.crear_evento = EVENTOS_ENTRE_REAL, CREAR_EVENTO_REAL
    puente._cache.clear()
    puente.PENDIENTE.clear()
    puente.ELIGIENDO.clear()
    puente._enviar = falso
    return puente


@prueba
def puente_sigue_la_redireccion_de_google():
    import puente
    from http.server import BaseHTTPRequestHandler, HTTPServer
    guardado = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):                                # Google: el POST responde con una redirección...
            guardado["cuerpo"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(302)
            self.send_header("Location", "/macros/echo?user_content_key=abc")
            self.end_headers()

        def do_GET(self):                                 # ...y la respuesta se lee con un GET
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True, "recibido": guardado["cuerpo"], "ruta": self.path}).encode())
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        r = puente._enviar(f"http://127.0.0.1:{srv.server_port}/macros/s/x/exec", {"accion": "hola", "clave": "k"})
        assert r == {"ok": True, "recibido": {"accion": "hola", "clave": "k"},
                     "ruta": "/macros/echo?user_content_key=abc"}, r
    finally:
        srv.shutdown()


@prueba
def puente_se_conecta_con_una_clave_al_azar():
    import puente
    original = puente._enviar
    falso = PuenteFalso(clave=None)
    puente = con_puente(falso)
    limpiar_config()
    (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_prueba", encoding="utf-8")
    try:
        assert "no parece" in puente.conectar("https://example.com/exec")
        assert not puente.conectado()
        assert "opción 15" in poderes.ejecutar("¿Tengo correos nuevos?")
        assert "opción 15" in poderes.ejecutar("Borra el práctico de mi agenda")
        url = "https://script.google.com/macros/s/ABC/exec"
        assert puente.conectar(url).startswith("¡Listo!")
        _, clave, groq = falso.hecho[0]
        assert len(clave) >= 40 and groq == "gsk_prueba", falso.hecho
        assert poderes.config()["puente"] == {"url": url, "clave": clave} and puente.conectado()
        assert [h[0] for h in falso.hecho[1:]] == ["hola", "contactos"], falso.hecho
        puente._enviar = lambda url, cuerpo, timeout=30: {"ok": False, "error": "El puente ya tiene dueño."}
        assert "propiedad CLAVE" in puente.conectar("https://script.google.com/macros/s/OTRO/exec")
    finally:
        puente._enviar = original


@prueba
def agenda_por_el_puente_mueve_y_borra_solo_si_confirmas():
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    zona = datetime.datetime.now().astimezone().tzinfo
    manana = datetime.date.today() + datetime.timedelta(days=1)

    def a_las(dia, h, m=0):
        return datetime.datetime.combine(dia, datetime.time(h, m), zona)
    try:
        # crear: directo, sin darle «Guardar»
        r = poderes.crear_evento("Práctico de Hematología", manana.isoformat(), "08:00")
        assert r.startswith("Listo, agendé «Práctico de Hematología» el ") and "8 de la mañana" in r, r
        assert [e[2] for e in poderes.eventos_entre(manana, 1)] == ["Práctico de Hematología"]
        assert "Hematología" in poderes.ejecutar("¿Qué tengo mañana?")

        # borrar: primero pregunta; «no» no toca nada
        r = poderes.ejecutar("Rojo, borra el práctico de hematología de mi agenda")
        assert r.startswith("¿Borro «Práctico de Hematología», el ") and "Di «sí»" in r, r
        assert poderes.ejecutar("no") == "Ok, no cambio nada."
        assert len(falso.eventos) == 1 and not any(h[0] == "borrar_evento" for h in falso.hecho)
        # si dices otra cosa, la pregunta se olvida: un «sí» después no borra nada
        poderes.ejecutar("Rojo, elimina el evento de mañana a las 8")
        poderes.ejecutar("¿Qué hora es?")
        assert poderes.ejecutar("sí") != "Listo, borré «Práctico de Hematología» de tu agenda."
        assert len(falso.eventos) == 1
        r = poderes.ejecutar("Rojo, elimina el evento de mañana a las 8")
        assert r.startswith("¿Borro «Práctico de Hematología»"), r
        assert poderes.ejecutar("Sí, bórralo") == "Listo, borré «Práctico de Hematología» de tu agenda."
        assert falso.eventos == []
        assert poderes.ejecutar("Borra el evento de cardiología de mi agenda") == "No encontré ese evento en tu agenda."

        # una clase que se repite: se mueve solo la de ese día, y conserva su hora si no dices otra
        lunes = datetime.date.today() + datetime.timedelta(days=2)
        primera = falso.agregar("Clase de Anatomía", a_las(lunes, 10), id_="serie")
        falso.agregar("Clase de Anatomía", a_las(lunes + datetime.timedelta(days=7), 10), id_="serie")
        r = poderes.ejecutar("Rojo, mueve la clase de anatomía a las 3 de la tarde")
        assert r.startswith("¿Muevo «Clase de Anatomía» del ") and "a las 3 de la tarde?" in r, r
        assert poderes.ejecutar("Dale nomás, muévelo") == f"Listo, moví «Clase de Anatomía» al {puente._cuando(primera)[3:]}."
        horas = sorted(datetime.datetime.fromisoformat(e["inicio"]).strftime("%d %H:%M") for e in falso.eventos)
        assert horas == sorted([a_las(lunes, 15).strftime("%d %H:%M"),
                                a_las(lunes + datetime.timedelta(days=7), 10).strftime("%d %H:%M")]), horas

        # dos eventos distintos: pregunta cuál, y entiende «el segundo»
        falso.eventos.clear()
        falso.agregar("Práctico de Anatomía", a_las(manana, 8))
        falso.agregar("Examen de Anatomía", a_las(manana, 14))
        r = poderes.ejecutar("Borra lo de anatomía de mi agenda")
        assert r.startswith("Encontré 2: «Práctico de Anatomía»") and "¿Cuál?" in r, r
        assert poderes.ejecutar("el segundo").startswith("¿Borro «Examen de Anatomía»")
        assert poderes.ejecutar("sí") == "Listo, borré «Examen de Anatomía» de tu agenda."
        assert [e["titulo"] for e in falso.eventos] == ["Práctico de Anatomía"]

        # el cerebro (Groq o Claude) usa lo mismo: pregunta y solo cambia con «sí»
        r = puente.preparar_cambio("mover", "práctico de anatomía", fecha=(manana + datetime.timedelta(days=1)).isoformat())
        assert r.startswith("¿Muevo «Práctico de Anatomía»") and "8 de la mañana?" in r, r
        assert puente.confirmar_cambio().startswith("Listo, moví «Práctico de Anatomía»")
        assert puente.confirmar_cambio() == "No tengo ningún cambio de agenda pendiente."

        # si Google no responde, lo dice (y la agenda usa la dirección iCal, si la tienes)
        def caido(url, cuerpo, timeout=30):
            raise OSError("sin internet")
        puente._enviar = caido
        puente._cache.clear()
        assert poderes.eventos_entre(manana, 1) is None
        assert poderes.ejecutar("Borra el práctico de mi agenda").startswith("No pude hablar con tu cuenta de Google")
    finally:
        puente._enviar = original
        puente.PENDIENTE.clear()
        puente.ELIGIENDO.clear()


@prueba
def gmail_por_el_puente_solo_lee():
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    try:
        assert poderes.ejecutar("¿Tengo correos nuevos?") == \
            "Tienes 2 correos sin leer. 1, de UNITEPC: Suspensión de clases. 2, de Banco: Tu extracto."
        assert poderes.ejecutar("Léeme el correo de la universidad") == \
            "Correo de UNITEPC, asunto: Suspensión de clases. Dice: Mañana no hay clases."
        assert falso.hecho[-1] == ("correos", {"buscar": "universidad in:inbox", "max": 1}), falso.hecho[-1]
        poderes.ejecutar("¿Hay correos de la universidad?")
        assert falso.hecho[-1][1]["buscar"] == "universidad newer_than:14d", falso.hecho[-1]
        assert "(Mañana no hay clases.)" in puente.para_cerebro_correos("")
        assert {h[0] for h in falso.hecho} == {"correos"}        # solo leer: nunca manda ni borra
    finally:
        puente._enviar = original


# ---------------------------------------------------------------- modos, pantalla y archivos
@prueba
def modo_estudio_avisa_con_carino_y_sin_insistir():
    import modos
    abiertas = []
    original = poderes.abrir_url
    poderes.abrir_url = lambda url, *a, **k: abiertas.append(url)
    try:
        assert poderes.ejecutar("Rojo, modo estudio").startswith("Modo estudio: abrí Focus Flow.")
        assert abiertas == [f"{poderes.SITIO}/focus-flow/"] and modos.ESTADO["modo"] == "estudio"
        t0 = 1000.0
        assert modos.paso("Anemias - Ninja Nerd - YouTube - Google Chrome", t0) is None        # recién llega
        assert modos.paso("Anemias - Ninja Nerd - YouTube - Google Chrome", t0 + 60) is None   # 1 minuto: nada
        aviso = modos.paso("Anemias - Ninja Nerd - YouTube - Google Chrome", t0 + 130)
        assert aviso and "YouTube" in aviso, aviso
        assert modos.paso("Anemias - Ninja Nerd - YouTube - Google Chrome", t0 + 300) is None  # no insiste
        assert modos.paso("Focus Flow", t0 + 310) is None
        assert modos.paso("Lofi - YouTube Music", t0 + 2000) is None                          # música: no cuenta
        assert modos.paso("(3) Instagram - Google Chrome", t0 + 2000) is None
        assert modos.paso("(3) Instagram - Google Chrome", t0 + 2200) is not None
        modos.ESTADO["distraido"] = "Instagram"
        assert poderes.ejecutar("Es para estudiar") == "Entendido, Instagram no cuenta hasta que termines de estudiar."
        assert modos.paso("(3) Instagram - Google Chrome", t0 + 4000) is None
        assert modos.paso("(3) Instagram - Google Chrome", t0 + 9000) is None
        assert poderes.ejecutar("Ya terminé de estudiar").startswith("Listo, salimos del modo estudio. Estuviste ")
        assert modos.ESTADO["modo"] is None and modos.paso("YouTube", t0 + 9999) is None
        assert poderes.ejecutar("Ayúdame a estudiar la anemia") != "Modo estudio: abrí Focus Flow."
    finally:
        poderes.abrir_url = original
        modos.ESTADO["modo"] = None


@prueba
def modo_examen_cuenta_los_dias_y_pregunta():
    import estudio
    import modos
    hoy = datetime.date.today()
    viernes = hoy + datetime.timedelta(days=3)
    poderes.eventos_entre = lambda desde, dias=1: [(viernes, "08:00", "Examen Parcial de Hematología", None)]
    original_url, original_quiz = poderes.abrir_url, estudio.empezar_quiz
    poderes.abrir_url = lambda *a, **k: None
    estudio.empezar_quiz = lambda tema, cantidad=5: f"Listo: {cantidad} preguntas de {tema}."
    try:
        r = poderes.ejecutar("Rojo, modo examen")
        assert r.startswith("Tu «Examen Parcial de Hematología» es el ") and "faltan 3 días" in r, r
        assert r.endswith("Listo: 5 preguntas de hematologia."), r
        assert modos.ESTADO["modo"] == "examen"
    finally:
        poderes.abrir_url, estudio.empezar_quiz = original_url, original_quiz
        modos.ESTADO["modo"] = None


@prueba
def buenas_noches_resume_manana_y_luego_calla():
    import modos
    manana = datetime.date.today() + datetime.timedelta(days=1)
    poderes.eventos_entre = lambda desde, dias=1: [(manana, "08:00", "Práctico de Hematología", None)] \
        if desde == manana else []
    original_pronostico = poderes.pronostico_datos
    poderes.pronostico_datos = lambda lugar: ("Cochabamba", {"daily": {
        "temperature_2m_min": [12, 11.6], "temperature_2m_max": [26, 25.4], "precipitation_probability_max": [0, 10]}})
    pantallas = []
    original_apagar = modos.apagar_pantalla
    modos.apagar_pantalla = lambda: pantallas.append("apagada")
    original_timer = threading.Timer
    threading.Timer = lambda segundos, f: types.SimpleNamespace(start=f)
    try:
        assert poderes.ejecutar("Me voy a dormir").startswith("Buenas noches")      # la frase llega a su modo
        r = modos.buenas_noches(ahora=datetime.datetime.combine(datetime.date.today(), datetime.time(22, 30)))
        assert r.startswith("Buenas noches") and "Mañana tienes 1: a las 8 de la mañana, Práctico de Hematología." in r, r
        assert "entre 12 y 25 grados, sin lluvia." in r and r.endswith("Que descanses."), r
        assert pantallas == ["apagada", "apagada"] and modos.callado()
        r = poderes.ejecutar("Buenos días")
        assert not modos.callado() and "Hoy no tienes nada en tu agenda." in r, r
    finally:
        poderes.pronostico_datos, modos.apagar_pantalla, threading.Timer = original_pronostico, original_apagar, original_timer
        modos.ESTADO["modo"] = None


@prueba
def pantalla_solo_si_lo_pides_y_elige_modelo_que_ve():
    import ojos
    limpiar_config()
    (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_prueba", encoding="utf-8")
    pedidos = []

    def pedir(ruta, cuerpo=None, clave=None):
        pedidos.append((ruta, cuerpo and cuerpo["model"]))
        if ruta == "/models":
            return {"data": [{"id": "openai/gpt-oss-120b"}, {"id": "qwen/qwen3.6-27b"}, {"id": "whisper-large-v3"}]}
        if cuerpo["model"] == "qwen/qwen3.6-27b":
            raise urllib.error.HTTPError(ruta, 400, "no ve imágenes", {}, None)
        assert cuerpo["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
        return {"choices": [{"message": {"content": "Es una pregunta de **anemias**: la respuesta es la B."}}]}
    original = gratis.pedir
    gratis.pedir = pedir
    capturas = []
    original_captura = ojos.captura
    ojos.captura = lambda max_ancho=1600: capturas.append(1) or b"jpeg"
    try:
        assert ojos.preguntar("toma una captura de pantalla", "Toma una captura de pantalla") is None
        assert ojos.preguntar("pon musica", "Pon música") is None and capturas == []
        r = ojos.ver("Rojo, ¿cuál es la respuesta correcta?", foto=b"jpeg")
        assert r == "Es una pregunta de anemias: la respuesta es la B.", r
        assert [m for _, m in pedidos[1:]] == ["qwen/qwen3.6-27b", "qwen/qwen3.8-27b"], pedidos
        assert poderes.config()["modelo_vision"] == "qwen/qwen3.8-27b"
    finally:
        gratis.pedir, ojos.captura = original, original_captura


@prueba
def buscar_archivos_por_nombre_y_abrir_por_numero():
    import archivos
    raiz = Path(tempfile.mkdtemp(prefix="rojo-archivos-"))
    (raiz / "Descargas").mkdir()
    (raiz / "U" / "Hemato").mkdir(parents=True)
    (raiz / "AppData").mkdir()
    for f in ("Descargas/Hematología - Anemias.pdf", "U/Hemato/anemias_resumen.docx", "U/Hemato/Hemato clase 3.pdf",
              "AppData/anemias cache.pdf", "Descargas/Notas finales.xlsx"):
        (raiz / f).write_bytes(b"x")
    os.utime(raiz / "U/Hemato/Hemato clase 3.pdf", (time.time() - 86400 * 3, time.time() - 86400 * 3))
    original = archivos.carpetas
    archivos.carpetas = lambda: [raiz]
    abiertos = []
    original_abrir = archivos.abrir
    archivos.abrir = lambda ruta: abiertos.append(ruta.name) or f"Abriendo «{ruta.stem}»."
    try:
        r = poderes.ejecutar("Rojo, busca el PDF de anemias")
        assert r.startswith("Encontré «Hematología - Anemias», PDF, en la carpeta Descargas, de hoy"), r
        assert poderes.ejecutar("abre el 1") == "Abriendo «Hematología - Anemias»." and abiertos == ["Hematología - Anemias.pdf"]
        r = poderes.ejecutar("¿Dónde están mis archivos de anemias?")
        assert r.startswith("Encontré 2.") and "AppData" not in r, r
        assert poderes.ejecutar("Abre el pdf de hemato clase") == "Abriendo «Hemato clase 3»."
        assert "No encontré cardiologia" in poderes.ejecutar("Busca el PDF de cardiología")
        assert archivos.preguntar("busca videos de anatomia en youtube") is None
    finally:
        archivos.carpetas, archivos.abrir = original, original_abrir
        shutil.rmtree(raiz, ignore_errors=True)


@prueba
def celular_se_conecta_con_un_codigo_que_se_borra_solo():
    import base64
    import celular
    import puente
    limpiar_config()
    assert "opción 15" in celular.mostrar_qr()
    poderes.guardar_config(nombre="doctor", ciudad="Cochabamba",
                           puente={"url": "https://script.google.com/macros/s/x/exec", "clave": "k" * 43})
    enlace = celular.enlace()
    assert enlace.startswith(f"{poderes.SITIO}/rojo-movil/#c=")
    codigo = enlace.split("#c=")[1]
    datos = json.loads(base64.urlsafe_b64decode(codigo + "=" * (-len(codigo) % 4)))
    assert datos == {"u": "https://script.google.com/macros/s/x/exec", "k": "k" * 43, "n": "doctor",
                     "ci": "Cochabamba", "a": "Rojo"}, datos
    abiertas, borrar = [], []
    original_url, original_timer = poderes.abrir_url, threading.Timer
    poderes.abrir_url = lambda url, *a, **k: abiertas.append(url)
    threading.Timer = lambda segundos, f: types.SimpleNamespace(start=lambda: borrar.append((segundos, f)))
    try:
        assert poderes.ejecutar("Rojo, conecta mi celular").startswith("Te puse el código en la pantalla")
        pagina = Path(jarvis.CARPETA) / "celular_qr.html"
        assert abiertas == [pagina.as_uri()] and "<svg" in pagina.read_text(encoding="utf-8")
        assert borrar[0][0] == 90
        borrar[0][1]()
        assert not pagina.exists()
        assert poderes.ejecutar("Mándale un mensaje a mi celular que ya llegué") != "Te puse el código en la pantalla"
    finally:
        poderes.abrir_url, threading.Timer = original_url, original_timer
        puente.PENDIENTE.clear()


# ---------------------------------------------------------------- diagnóstico, novedades y recordatorios
@prueba
def diagnostico_dice_que_falla_y_que_falta():
    import diagnostico
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_prueba", encoding="utf-8")
    originales = (diagnostico.urllib.request.urlopen, gratis.pedir, getattr(sys.modules["sounddevice"], "query_devices", None))
    diagnostico.urllib.request.urlopen = lambda *a, **k: types.SimpleNamespace()
    gratis.pedir = lambda ruta, cuerpo=None, clave=None: {"data": []}
    sys.modules["sounddevice"].query_devices = lambda kind=None: {"name": "Micrófono (Realtek)"}
    try:
        r = poderes.ejecutar("Rojo, diagnóstico")
        assert r.startswith("Encontré 1 problema: Puente de Google, tiene la versión 1 y hace falta la "
                            f"{puente.VERSION_ESPERADA}"), r
        assert "Te falta configurar: Tus apps" in r and "Contactos de WhatsApp" in r, r
        puente._enviar = lambda url, cuerpo, timeout=30: {"ok": True, "version": puente.VERSION_ESPERADA}
        r = diagnostico.hablado(diagnostico.revisar())
        assert r.startswith("Lo importante funciona bien. Te falta configurar:"), r
    finally:
        puente._enviar = original
        diagnostico.urllib.request.urlopen, gratis.pedir, sys.modules["sounddevice"].query_devices = originales


@prueba
def informe_sin_claves_ni_datos():
    import diagnostico
    import puente
    limpiar_config()
    poderes.guardar_config(puente={"url": "https://script.google.com/macros/s/AKfycbxSECRETO123/exec", "clave": "c" * 43})
    sucio = ("gsk_ABCDEF123456 sk-ant-api03-xyzxyzxyz https://script.google.com/macros/s/AKfycbxSECRETO123/exec "
             + "c" * 43 + " persona@gmail.com +591 7123 4567 71234567 a las 20:15 del 30/11/2026")
    limpio = diagnostico.tachar(sucio)
    for secreto in ("ABCDEF123456", "xyzxyz", "AKfycbxSECRETO123", "c" * 43, "persona@", "7123 4567", "71234567"):
        assert secreto not in limpio, (secreto, limpio)
    assert "20:15 del 30/11/2026" in limpio, limpio
    carpeta = Path(tempfile.mkdtemp(prefix="rojo-docs-"))
    original_docs, original_revisar = poderes.documentos, diagnostico.revisar
    poderes.documentos = lambda: carpeta
    diagnostico.revisar = lambda: [{"nombre": "Internet", "ok": True, "detalle": "conectado"}]
    (Path(jarvis.CARPETA) / "rojo.log").write_text("Tú: guarda el número de mi mamá: 71234567\n", encoding="utf-8")
    try:
        r = poderes.ejecutar("Copia el informe")
        assert "Documentos, carpeta Rojo" in r, r
        texto = (carpeta / "Rojo" / "Informe de Rojo.txt").read_text(encoding="utf-8")
        assert "✅ Internet: conectado" in texto and "71234567" not in texto and "Informe de Rojo · versión" in texto
    finally:
        poderes.documentos, diagnostico.revisar = original_docs, original_revisar
        (Path(jarvis.CARPETA) / "rojo.log").unlink(missing_ok=True)
        shutil.rmtree(carpeta, ignore_errors=True)


@prueba
def novedades_una_vez_despues_de_actualizar():
    import diagnostico
    limpiar_config()
    v = diagnostico.version()
    assert v in diagnostico.NOVEDADES, f"Falta contar qué hay de nuevo en la versión {v} (diagnostico.NOVEDADES)"
    r = diagnostico.para_el_saludo()
    assert r.startswith(f"Me actualicé a la versión {v}.") and r.endswith("dime: ¿qué hay de nuevo?"), r
    assert diagnostico.para_el_saludo() == ""
    assert poderes.ejecutar("¿Qué hay de nuevo?").startswith(f"En la versión {v}:")


@prueba
def recordatorios_a_una_hora_y_tambien_en_el_celular():
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    originales = (threading.Timer, threading.Thread)
    temporizadores = []
    threading.Timer = lambda segundos, f: types.SimpleNamespace(start=lambda: temporizadores.append(segundos))
    threading.Thread = lambda target=None, daemon=None, args=(): types.SimpleNamespace(start=lambda: target(*args))
    try:
        assert puente._leer_frase("a las ocho menos cuarto")[2] == ["07:45", "19:45"]
        assert puente._leer_frase("a las doce de la noche")[2] == ["00:00"]
        assert puente._leer_frase("al mediodia")[2] == ["12:00"]
        manana = datetime.date.today() + datetime.timedelta(days=1)
        r = poderes.ejecutar("Rojo, recuérdame mañana a las ocho y media de la noche estudiar anatomía")
        assert r == "Listo. Te recuerdo estudiar anatomía mañana a las 8:30 de la noche. También te suena en el celular.", r
        accion, datos = falso.hecho[-1]
        assert accion == "crear_evento" and datos["titulo"] == "⏰ estudiar anatomía" and datos["aviso"] == 0, falso.hecho[-1]
        assert datos["inicio"].startswith(f"{manana.isoformat()}T20:30"), datos
        esperado = (datetime.datetime.combine(manana, datetime.time(20, 30)) - datetime.datetime.now()).total_seconds()
        assert abs(temporizadores[-1] - esperado) < 5, (temporizadores, esperado)
        assert poderes.ejecutar("Recuérdame en 20 minutos llamar a mi mamá") == \
            "Listo. En 20 minutos te recuerdo llamar a mi mamá. También te suena en el celular."
        assert falso.hecho[-1][1]["titulo"] == "⏰ llamar a mi mamá"
        # los recordatorios no se anuncian 30 y 10 minutos antes como si fueran eventos; tu día va a la pantalla
        ahora = datetime.datetime.now().astimezone()
        falso.eventos.clear()
        falso.agregar("⏰ tomar agua", ahora + datetime.timedelta(minutes=8))
        falso.agregar("Práctico", ahora + datetime.timedelta(minutes=9))
        puente._cache.clear()
        dichos, dias = [], []
        poderes.AVISAR, poderes.AL_LEER_AGENDA = dichos.append, dias.append
        import time as reloj
        original_sleep = reloj.sleep

        def dormir(_):
            raise KeyboardInterrupt
        reloj.sleep = dormir
        try:
            poderes.vigilar_agenda()
        except KeyboardInterrupt:
            pass
        finally:
            reloj.sleep = original_sleep
            poderes.AL_LEER_AGENDA = lambda eventos: None
        assert len(dichos) == 1 and "Práctico" in dichos[0], dichos
        assert [e[2] for e in dias[0]] == ["⏰ tomar agua", "Práctico"], dias
        assert poderes.hora_hablada("12:00") == "12 del mediodía" and poderes.hora_hablada("00:30") == "12:30 de la noche"
    finally:
        puente._enviar = original
        threading.Timer, threading.Thread = originales


@prueba
def puente_reintenta_solo_lo_que_lee_y_correos_importantes():
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    fallas = {"quedan": 1}

    def a_veces(url, cuerpo, timeout=30):
        if fallas["quedan"]:
            fallas["quedan"] -= 1
            raise OSError("se cortó")
        return falso(url, cuerpo, timeout)
    puente._enviar = a_veces
    original_sleep = puente.time.sleep
    puente.time.sleep = lambda s: None
    try:
        assert puente.llamar("agenda", desde=datetime.datetime.now().astimezone().isoformat(), dias=1)["ok"]
        fallas["quedan"] = 1
        try:
            puente.llamar("borrar_evento", id="x", en="y")
            assert False, "no debía reintentar un borrado"
        except OSError:
            pass
        r = poderes.ejecutar("¿Tengo correos importantes?")
        assert r.startswith("Tienes 2 importantes sin leer. 1, de UNITEPC"), r
        assert falso.hecho[-1][1]["buscar"] == "is:unread is:important in:inbox"
    finally:
        puente._enviar = original
        puente.time.sleep = original_sleep


# ---------------------------------------------------------------- versión 34: lo que se corrigió en la revisión
@prueba
def frases_que_no_se_confunden():
    import oficina
    import modos
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    pedidos = []
    original_doc, original_url = oficina.documento_sobre, poderes.abrir_url
    oficina.documento_sobre = lambda tema, con_apuntes=False: pedidos.append(tema) or "documento"
    poderes.abrir_url = lambda *a, **k: None
    originales = (threading.Timer, threading.Thread)
    threading.Timer = lambda segundos, f: types.SimpleNamespace(start=lambda: None, daemon=True)
    threading.Thread = lambda target=None, daemon=None, args=(): types.SimpleNamespace(start=lambda: target(*args))
    try:
        # «hazme un informe sobre…» es un documento de Word, no el informe de fallas de Rojo
        assert poderes.ejecutar("Hazme un informe sobre la anemia ferropénica") == "documento"
        assert pedidos == ["la anemia ferropénica"], pedidos
        # «recuérdame…» gana a los modos, al correo y a la agenda
        r = poderes.ejecutar("Recuérdame mañana a las 8 que voy a estudiar anatomía")
        assert r.startswith("Listo. Te recuerdo") and "estudiar anatomía" in r and modos.ESTADO["modo"] is None, r
        r = poderes.ejecutar("Recuérdame en 10 minutos revisar mis correos")
        assert r.startswith("Listo. En 10 minutos te recuerdo revisar mis correos"), r
        # un «¿qué?» o un «eso» sueltos no confirman un borrado; «claro que sí» sí
        assert not puente._es_si("que") and not puente._es_si("eso") and not puente._es_si("va")
        assert puente._es_si("claro que si") and puente._es_si("si borralo nomas")
        # «el cuarto» de la lista sí; «las ocho y cuarto» no es un ordinal
        lista = [{"id": f"e{i}", "titulo": f"Clase {i}", "inicio": "2026-12-05T12:00:00+00:00"} for i in range(5)]
        assert puente._elegido("el segundo", lista)["id"] == "e1"
        assert puente._elegido("la de las ocho y cuarto", lista) is None
        # «mueve … a las ocho» con la hora en palabras
        manana = datetime.date.today() + datetime.timedelta(days=1)
        zona = datetime.datetime.now().astimezone().tzinfo
        falso.agregar("Clase de Anatomía", datetime.datetime.combine(manana, datetime.time(10), zona))
        r = poderes.ejecutar("Mueve la clase de anatomía a las ocho")
        assert r.startswith("¿Muevo «Clase de Anatomía»") and "a las 8 de la mañana?" in r, r
        poderes.ejecutar("no")
        # «conecta mi celular» sí; «pon el celular en silencio» no
        assert "opción" not in (poderes.ejecutar("pon el celular en silencio") or "")
    finally:
        puente._enviar = original
        oficina.documento_sobre, poderes.abrir_url = original_doc, original_url
        threading.Timer, threading.Thread = originales


@prueba
def puente_reconectado_conserva_la_clave_y_los_contactos():
    import puente
    original = puente._enviar
    falso = PuenteFalso(clave=None)
    con_puente(falso)
    limpiar_config()
    (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_vieja", encoding="utf-8")
    try:
        url = "https://script.google.com/macros/s/ABC/exec"
        assert puente.conectar(url).startswith("¡Listo!")
        clave = poderes.config()["puente"]["clave"]
        falso("", {"accion": "contactos", "clave": clave, "guardar": {"papa": {"nombre": "Papá", "numero": "+59170000000"}}})
        assert puente.conectar(url).startswith("¡Listo!")          # otra vez con la misma dirección
        assert poderes.config()["puente"]["clave"] == clave       # el celular sigue conectado
        assert "papa" in poderes.contactos()                       # el contacto del celular no se perdió
        (Path(gratis.CARPETA) / "clave_groq.txt").write_text("gsk_nueva", encoding="utf-8")
        assert puente.actualizar_groq() == "Tu celular también usa la clave nueva."
        assert falso.hecho[-1] == ("configurar", clave, "gsk_nueva"), falso.hecho[-1]
    finally:
        puente._enviar = original


@prueba
def config_se_guarda_entera_aunque_escriban_varios_a_la_vez():
    limpiar_config()
    hilos = [threading.Thread(target=poderes.guardar_config, kwargs={f"dato{i}": i}) for i in range(12)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    datos = poderes.config()
    assert all(datos.get(f"dato{i}") == i for i in range(12)), datos
    assert not list(Path(jarvis.CARPETA).glob("config.json.nuevo"))


@prueba
def noche_novedades_y_recordatorios_del_celular():
    import diagnostico
    import modos
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    hoy = datetime.date.today()
    zona = datetime.datetime.now().astimezone().tzinfo
    falso.agregar("Práctico de Hematología", datetime.datetime.combine(hoy, datetime.time(8), zona) + datetime.timedelta(days=1))
    original_pronostico, original_timer = poderes.pronostico_datos, threading.Timer
    poderes.pronostico_datos = lambda lugar: (_ for _ in ()).throw(OSError("sin internet"))
    threading.Timer = lambda segundos, f: types.SimpleNamespace(start=lambda: None)
    try:
        # pasada la medianoche, «buenas noches» cuenta lo del día que empieza
        madrugada = datetime.datetime.combine(hoy + datetime.timedelta(days=1), datetime.time(1, 0))
        r = modos.buenas_noches(ahora=madrugada)
        assert "Mañana tienes 1: a las 8 de la mañana, Práctico de Hematología." in r, r
        modos.ESTADO["modo"] = None
        # el saludo cuenta lo nuevo una vez (como mucho dos titulares)
        limpiar_config()
        v = diagnostico.version()
        r = diagnostico.para_el_saludo()
        assert r.startswith(f"Me actualicé a la versión {v}. {diagnostico.TITULARES[v]}"), r
        assert r.count(".") <= 4 and diagnostico.para_el_saludo() == ""
        # un recordatorio que pusiste en el celular también suena en la laptop, a su hora
        con_puente(falso)
        ahora = datetime.datetime.now().astimezone()
        falso.eventos.clear()
        falso.agregar("⏰ sacar la ropa", ahora + datetime.timedelta(seconds=10))
        propio = ahora + datetime.timedelta(seconds=20)
        falso.agregar("⏰ tomar agua", propio)
        poderes.RECORDATORIOS_PROPIOS.add(("⏰ tomar agua", propio.strftime("%Y-%m-%dT%H:%M")))
        dichos = []
        poderes.AVISAR = dichos.append
        import time as reloj
        original_sleep = reloj.sleep

        def dormir(_):
            raise KeyboardInterrupt
        reloj.sleep = dormir
        try:
            poderes.vigilar_agenda()
        except KeyboardInterrupt:
            pass
        finally:
            reloj.sleep = original_sleep
        assert dichos == ["Te recuerdo: sacar la ropa."], dichos
    finally:
        puente._enviar = original
        poderes.pronostico_datos, threading.Timer = original_pronostico, original_timer
        poderes.RECORDATORIOS_PROPIOS.clear()


@prueba
def como_me_fue_esta_semana():
    import apps
    limpiar_config()
    hoy = datetime.date.today()
    dias = lambda ganados: [{"d": (hoy - datetime.timedelta(days=6 - i)).isoformat(), "p": 80, "w": i < ganados}
                            for i in range(7)]
    apps.guardar(json.dumps({"app": "valq", "v": 1, "today": hoy.isoformat(), "streak": 3, "days": dias(5),
                             "week": {"n": 3, "start": hoy.isoformat(), "len": 7, "won": 4, "goal": 6}}))
    apps.guardar(json.dumps({"app": "bitacora", "v": 1, "today": hoy.isoformat(), "days": dias(6)}))
    apps.guardar(json.dumps({"app": "focusflow", "v": 1, "today": hoy.isoformat(), "days": dias(2),
                             "examIn": 3, "examName": "Hematología"}))
    poderes.eventos_entre = lambda desde, dias=1: [(hoy, "10:00", "Clase", None), (hoy, "11:00", "⏰ agua", None)]
    try:
        r = poderes.ejecutar("¿Cómo me fue esta semana?")
        assert r == ("En los últimos 7 días: Val Q: ganaste 5 de 7 días (en la semana 3 del ciclo llevas 4 de 6 para "
                     "ganarla); Bitácora: 6 de 7 días limpios; Focus Flow: llegaste a tu meta 2 de 7 días. "
                     "Donde mejor te fue: Bitácora. Lo que viene: tu próximo examen de Hematología es en 3 días y en "
                     "los próximos 7 días tienes 1 evento en tu agenda."), r
        assert poderes.ejecutar("¿Qué tengo esta semana?") != r            # eso sigue siendo tu agenda
    finally:
        (Path(jarvis.CARPETA) / "apps.json").unlink(missing_ok=True)
        poderes.eventos_entre = EVENTOS_ENTRE_REAL


@prueba
def menu_nuevo_se_cambia_apenas_llega():
    origen = Path(os.environ["ROJO_ORIGEN"])
    cambio = 'if exist "%~f0.nuevo" ( move /y "%~f0.nuevo" "%~f0" >nul & "%~f0" %* & exit /b )'
    for bat in ("jarvis.bat", "iniciar_jarvis.bat"):
        lineas = (origen / bat).read_text(encoding="utf-8").splitlines()
        assert lineas[1] == cambio, (bat, lineas[1])                        # al abrirse
        i = lineas.index("python actualizar.py")
        assert cambio in lineas[i + 1:i + 3], (bat, lineas[i + 1:i + 3])  # y justo después de actualizarse

@prueba
def puente_explica_que_corregir():
    import puente
    from http.server import BaseHTTPRequestHandler, HTTPServer
    respuesta = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(respuesta["codigo"])
            self.end_headers()
            self.wfile.write(respuesta["texto"].encode())
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/macros/s/x/exec"
    puente.probar = PROBAR_REAL
    try:
        for codigo, texto, esperado in [
                (200, '<html><a href="https://accounts.google.com/ServiceLogin">Iniciar sesión</a></html>', "Cualquier usuario"),
                (200, "No se encontró la función de secuencia de comandos: doGet", "Nueva versión"),
                (404, "Not found", "no existe"),
                (200, '{"ok": true, "puente": "Rojo", "version": 2}', "")]:
            respuesta.update(codigo=codigo, texto=texto)
            r = puente.probar(url)
            assert (esperado in r) if esperado else r == "", (codigo, r)
    finally:
        srv.shutdown()

@prueba
def ordenes_del_celular_y_voz_para_el_celular():
    import puente
    original = puente._enviar
    falso = PuenteFalso()
    con_puente(falso)
    falso.ordenes = [{"id": "o1", "texto": "pon música de Soda Stereo"}]
    hechas = []

    def hacer(texto):
        hechas.append(texto)
        puente.ORDENES["activo"] = False                  # una sola vuelta en la prueba
        return "Poniendo Soda Stereo."
    originales = (threading.Thread, puente.time.sleep)
    threading.Thread = lambda target=None, daemon=None, args=(): types.SimpleNamespace(start=lambda: target(*args))
    puente.time.sleep = lambda s: None
    eleven = Path(jarvis.CARPETA) / "clave_elevenlabs.txt"
    try:
        puente.ORDENES["activo"] = False
        puente.escuchar_ordenes(hacer)
        assert hechas == ["pon música de Soda Stereo"], hechas
        assert ("orden_responder", {"id": "o1", "respuesta": "Poniendo Soda Stereo."}) in falso.hecho, falso.hecho
        assert "eleven" not in puente.claves_para_el_celular()
        eleven.write_text("sk_prueba", encoding="utf-8")
        claves = puente.claves_para_el_celular()
        assert claves["eleven"] == "sk_prueba" and claves["voz_eleven"] == puente.VOZ_CELULAR, claves
        poderes.guardar_config(motor="eleven", voz="bIHbv24MWmeRgasZH58o")
        assert puente.claves_para_el_celular()["voz_eleven"] == "bIHbv24MWmeRgasZH58o"   # la misma de la laptop
    finally:
        puente._enviar = original
        threading.Thread, puente.time.sleep = originales
        puente.ORDENES["activo"] = False
        eleven.unlink(missing_ok=True)

@prueba
def cerrar_ventanas_sin_perder_tus_pestanas():
    v = [(1, "Rojo", "Chrome_WidgetWin_1"),                                   # la pantalla de Rojo: nunca
         (2, "Rojo (no cierres esta ventana: minimizala)", "ConsoleWindowClass"),
         (3, "Anemias - Ninja Nerd - YouTube - Google Chrome", "Chrome_WidgetWin_1"),
         (4, "Documento1 - Word", "OpusApp"),
         (5, "Descargas", "CabinetWClass"),
         (6, "WhatsApp", "ApplicationFrameWindow")]
    plan = poderes.plan_cerrar
    assert plan("youtube", v) == [("pestana", 3)]                    # solo esa pestaña, no todo Chrome
    assert plan("Word", v) == [("cerrar", 4)]
    assert plan("el explorador de archivos", v) == [("cerrar", 5)]
    assert plan("descargas", v) == [("cerrar", 5)]
    assert plan("whatsapp", v) == [("cerrar", 6)]
    assert plan("", v) == [("pestana", 3)]                           # «ciérralo»: la de adelante (no la de Rojo)
    assert plan("eso", v, ultimo="Word") == [("cerrar", 4)]          # lo último que abrió Rojo
    assert plan("la pestana", v[:2]) == [("nada", "No veo ninguna ventana para cerrar.")]
    assert plan("chrome", v) == [("cerrar", 3)]                      # «cierra Chrome»: la ventana entera
    assert plan("la musica", v) == [("musica",)]
    assert plan("spotify", v)[0][0] == "nada"


@prueba
def stop_para_la_musica():
    original = poderes.parar_musica
    paradas = []
    poderes.parar_musica = lambda: paradas.append(1) or "Listo, paré la música."
    cerrar_antes, poderes.cerrar = poderes.cerrar, CERRAR_REAL
    try:
        for frase in ("Stop", "Rojo, stop", "Para", "Para la música", "Detén la música", "Basta", "Apaga la música",
                      "Quita la música", "Cierra la música", "Ya basta por favor"):
            r = poderes.ejecutar(frase)
            assert r == "Listo, paré la música.", (frase, r)
        assert len(paradas) == 10
        assert poderes.ejecutar("Para qué sirve el hígado") != "Listo, paré la música."
    finally:
        poderes.parar_musica, poderes.cerrar = original, cerrar_antes

@prueba
def oido_se_acostumbra_a_la_musica_y_vuelve_con_el_silencio():
    musica = (np.sin(np.linspace(0, 2000, jarvis.FRECUENCIA * 3)) * 0.05).astype(np.float32)   # 3 s de música
    ruido = jarvis.nuevo_ruido(0.005, musica, 2.5, np)
    energia = float(np.sqrt(np.mean(musica ** 2)))
    assert ruido * 2.5 > energia, (ruido, energia)             # la música ya no lo despierta
    assert jarvis.nuevo_ruido(0.005, musica * 20, 2.5, np) == 0.08   # nunca se vuelve sordo del todo
    assert jarvis.nuevo_ruido(0.005, musica[:100], 2.5, np) == 0.005  # un ruidito corto no cambia nada


@prueba
def tocar_el_nucleo_lo_calla():
    sd = sys.modules["sounddevice"]
    sonando = {"activo": False}
    class Sonido:
        active = property(lambda self: sonando["activo"])
    stream = Sonido()
    originales = {k: getattr(sd, k, None) for k in ("play", "stop", "get_stream", "wait")}
    def tocar(*a, **k):                                     # suena, y a la mitad tocas el núcleo
        sonando.update(activo=True)
        voz.callar()
    sd.play = tocar
    sd.stop = lambda: sonando.update(activo=False)
    sd.get_stream = lambda: stream
    sd.wait = lambda: None
    voz = jarvis.Voz.__new__(jarvis.Voz)
    voz.np, voz.sd = np, sd
    voz.parar = threading.Event()
    sintetizadas = []
    voz._sintetizar = lambda t: sintetizadas.append(t) or (np.zeros(10, dtype=np.int16), 22050)
    try:
        t0 = time.time()
        voz.decir("Primera frase bastante larga para que suene un rato. Segunda frase que ya no debe sonar. "
                  "Tercera frase que tampoco.")
        assert time.time() - t0 < 2 and not sonando["activo"], "no se calló"
        assert len(sintetizadas) <= 2, sintetizadas
    finally:
        for k, v in originales.items():
            if v is None:
                if hasattr(sd, k):
                    delattr(sd, k)
            else:
                setattr(sd, k, v)

# ---------------------------------------------------------------- correr
if __name__ == "__main__":
    import io
    import contextlib
    fallas = 0
    for f in PRUEBAS:
        salida = io.StringIO()
        try:
            with contextlib.redirect_stdout(salida):
                f()
            print(f"  ✓ {f.__name__.replace('_', ' ')}")
        except Exception as e:
            fallas += 1
            print(f"  ✗ {f.__name__.replace('_', ' ')}: {type(e).__name__}: {e}")
    print(f"\n{len(PRUEBAS) - fallas} de {len(PRUEBAS)} pruebas pasaron.")
    sys.exit(1 if fallas else 0)
