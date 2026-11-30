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
        if f.suffix in (".py", ".html", ".bat", ".ico", ".txt", ".md") or f.name in ("VERSION", "ARCHIVOS"):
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
    seguidos = set(seguidos) - {".gitignore", "VERSION", "pruebas.py"}
    nuevos = {f.name for f in origen.iterdir() if f.is_file()} & (lista | seguidos)
    assert lista >= seguidos, f"Faltan en ARCHIVOS: {seguidos - lista}"
    assert lista <= nuevos | {"ARCHIVOS"}, f"ARCHIVOS nombra archivos que no existen: {lista - nuevos}"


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
