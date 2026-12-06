"""
Diagnóstico y novedades de Rojo.

- «Rojo, diagnóstico» (o jarvis.bat, opción 17): revisa internet, Groq, el puente de Google, la agenda, el micrófono,
  tus apps, tus apuntes, tus contactos y el arranque con Windows, y te dice qué falla y qué falta configurar.
- «Rojo, copia el informe»: deja en el portapapeles (y en Documentos\\Rojo\\Informe de Rojo.txt) un informe para
  mandárselo a quien te ayuda con Rojo. Las claves, correos y números de teléfono se tachan solos; igual, léelo
  antes de mandarlo.
- «¿Qué hay de nuevo?»: lo que Rojo aprendió en las últimas versiones. Después de actualizarse, lo cuenta una vez
  en el saludo.
"""

import datetime
import os
import platform
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import poderes

NOVEDADES = {
    39: ("Si tocas mi círculo mientras hablo, me callo. Con música o ruido constante ya no me "
         "despierto a cada rato, y después de responderte ya no confundo el eco de mi voz con tu silencio."),
    38: ("Ahora entiendo «stop», «para», «basta» y «apaga la música»: cierro la música que puse yo, o la pauso si es "
         "de otro lado. Al cerrar, si es una pestaña cierro solo esa (nunca todo Chrome), encuentro las carpetas abiertas "
         "y si algo no se cierra (porque pregunta si guardar) te lo digo."),
    37: ("Desde tu celular puedes darme órdenes en la laptop: dile «en la laptop, pon música» o «¿está prendida mi "
         "laptop?». Y el celular ya habla con tu voz de ElevenLabs. Para eso actualiza el puente una vez: opción 15."),
    36: ("La opción 15 ya no abre otro proyecto si ya tienes el puente: pegas la URL y listo, y si algo falla te "
         "digo exactamente qué corregir."),
    35: "Cuando me actualizo, mi menú de jarvis.bat también se cambia al instante: ya no queda el viejo abierto.",
    34: ("Te cuento cómo te fue en la semana: dime «¿cómo me fue esta semana?». Además corregí detalles: un «¿qué?» "
         "ya no cuenta como «sí» al borrar un evento, los recordatorios que pones en el celular también suenan en la "
         "laptop, y «recuérdame…» ya no se confunde con otras órdenes."),
    33: ("Mi menú de jarvis.bat ya dice Rojo: la opción 4 es Rojo con pantalla, la 15 el puente de Google, la 16 "
         "tu celular y la 17 el diagnóstico."),
    32: ("Ahora me reviso solo: dime «diagnóstico» y te digo si algo falla o falta configurar, y «copia el informe» "
         "si quieres mandar una falla. Tus recordatorios también te suenan en el celular, entiendo horas como «a las "
         "ocho y media», te leo solo los correos importantes si me lo pides, y mi pantalla muestra tu día."),
    31: "Ya vivo también en tu celular: dime «conecta mi celular» y escanea el código con la cámara.",
    30: ("Tengo modo estudio, modo examen y buenas noches; miro tu pantalla si me lo pides y busco tus archivos por "
         "su nombre."),
    29: ("Con el puente de Google leo tu agenda al instante, agendo, muevo y borro eventos (siempre te pregunto "
         "antes) y leo tu Gmail."),
    28: "Escribo en Word y armo documentos y tablas de Excel.",
    27: "Estudio contigo con tus PDFs: te explico, te resumo y te tomo examen oral.",
    26: "Te dejo mensajes de WhatsApp listos y solo los envío si me dices «envíalo».",
}


TITULARES = {39: "Si tocas mi círculo mientras hablo, me callo.", 38: "Ahora entiendo «stop» para la música y cierro mejor las ventanas.", 37: "Ahora me puedes dar órdenes desde el celular; actualiza el puente con la opción 15.", 36: "La opción 15 te dice qué corregir.", 35: "Mi menú se actualiza al instante.", 34: "Ahora te cuento cómo te fue en la semana.", 33: "Mi menú ya dice Rojo.",
             32: "Ahora me reviso solo: dime «diagnóstico».", 31: "Ya vivo también en tu celular.",
             30: "Tengo modo estudio, modo examen y buenas noches.", 29: "Muevo y borro eventos de tu agenda."}
PRIMERA_CON_NOVEDADES = 32          # antes de esta versión, Rojo no contaba novedades


def version() -> int:
    try:
        return int((poderes.CARPETA / "VERSION").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


# ---------------------------------------------------------------- revisar
def _resultado(nombre, ok, detalle):
    """ok: True (bien), False (falla), None (falta configurar, pero no es urgente)."""
    return {"nombre": nombre, "ok": ok, "detalle": detalle}


def revisar() -> list:
    import gratis
    import puente
    resultados = []
    try:
        urllib.request.urlopen(urllib.request.Request("https://www.google.com/generate_204", headers=poderes.NAVEGADOR),
                               timeout=6)
        internet = True
        resultados.append(_resultado("Internet", True, "conectado"))
    except Exception:
        internet = False
        resultados.append(_resultado("Internet", False, "sin conexión: revisa el wifi"))

    if not gratis.leer_clave():
        resultados.append(_resultado("Cerebro Groq", False, "falta tu clave de Groq: jarvis.bat, opción 11"))
    elif internet:
        try:
            gratis.pedir("/models")
            resultados.append(_resultado("Cerebro Groq", True, f"listo ({gratis.modelo().split('/')[-1]})"))
        except urllib.error.HTTPError as e:
            resultados.append(_resultado("Cerebro Groq", False, "Groq no acepta tu clave: vuelve a ponerla, opción 11"
                                         if e.code in (401, 403) else f"Groq respondió con el error {e.code}"))
        except Exception as e:
            resultados.append(_resultado("Cerebro Groq", False, f"no responde ({str(e)[:60]})"))

    if not puente.conectado():
        resultados.append(_resultado("Puente de Google", None,
                                     "sin conectar (agenda al instante, Gmail y el celular): opción 15"))
    elif internet:
        try:
            v = int(puente.llamar("hola").get("version") or 0)
            if v < puente.VERSION_ESPERADA:
                resultados.append(_resultado("Puente de Google", False, f"tiene la versión {v} y hace falta la "
                                             f"{puente.VERSION_ESPERADA}: actualízalo con la opción 15"))
            else:
                resultados.append(_resultado("Puente de Google", True, f"conectado (versión {v})"))
        except Exception as e:
            resultados.append(_resultado("Puente de Google", False, f"no responde: {str(e)[:80]}"))

    if puente.conectado():
        resultados.append(_resultado("Agenda", True, "por el puente, al instante"))
    elif poderes.config().get("calendario"):
        resultados.append(_resultado("Agenda", True, "por la dirección iCal (llega con retraso)"))
    else:
        resultados.append(_resultado("Agenda", None, "sin conectar: opción 15"))

    try:
        import sounddevice as sd
        dispositivo = sd.query_devices(kind="input")
        resultados.append(_resultado("Micrófono", True, dispositivo.get("name") or "listo"))
    except Exception:
        resultados.append(_resultado("Micrófono", False, "no encuentro el micrófono: opción 12"))

    import apps
    hablaron = [a["app"] for a in apps.conectadas() if a["hora"]]
    resultados.append(_resultado("Tus apps", True if hablaron else None, ", ".join(hablaron) if hablaron
                                 else "ninguna me habló todavía: «Conectar mis apps» en mi pantalla"))

    try:
        import estudio
        n = len(estudio.archivos())
    except Exception:
        n = 0
    resultados.append(_resultado("Apuntes para estudiar", True if n else None,
                                 f"{n} archivo{'s' if n != 1 else ''}" if n else "no hay PDFs en tus carpetas: opción 14"))

    c = len(poderes.contactos())
    resultados.append(_resultado("Contactos de WhatsApp", True if c else None, f"{c} guardado{'s' if c != 1 else ''}"
                                 if c else "ninguno: «guarda el número de mi mamá: …»"))

    if poderes.EN_WINDOWS:
        inicio = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup/Jarvis.lnk"
        resultados.append(_resultado("Arranca con Windows", True if inicio.exists() else None,
                                     "sí" if inicio.exists() else "no: opción 9"))
    return resultados


def hablado(resultados) -> str:
    fallas = [r for r in resultados if r["ok"] is False]
    faltan = [r for r in resultados if r["ok"] is None]
    if not fallas and not faltan:
        return "Todo en orden: internet, Groq, el puente, la agenda, el micrófono y tus apps."
    partes = []
    if fallas:
        partes.append(f"Encontré {len(fallas)} problema{'s' if len(fallas) > 1 else ''}: "
                      + "; ".join(f"{r['nombre']}, {r['detalle']}" for r in fallas) + ".")
    else:
        partes.append("Lo importante funciona bien.")
    if faltan:
        partes.append("Te falta configurar: " + "; ".join(f"{r['nombre']}, {r['detalle']}" for r in faltan) + ".")
    return " ".join(partes)


def tabla(resultados) -> str:
    marca = {True: "✅", False: "❌", None: "➖"}
    return "\n".join(f"{marca[r['ok']]} {r['nombre']}: {r['detalle']}" for r in resultados)


def diagnostico() -> str:
    resultados = revisar()
    print("\n" + tabla(resultados) + "\n")
    return hablado(resultados)


# ---------------------------------------------------------------- informe para mandar
def tachar(texto: str) -> str:
    """Quita claves, la dirección y la clave del puente, correos y números de teléfono."""
    import puente
    clave = puente.datos().get("clave")
    if clave:
        texto = texto.replace(clave, "***")
    texto = re.sub(r"gsk_[A-Za-z0-9]{6,}", "gsk_***", texto)
    texto = re.sub(r"sk-ant-[A-Za-z0-9_-]{6,}", "sk-ant-***", texto)
    texto = re.sub(r"sk_[A-Za-z0-9]{16,}", "sk_***", texto)
    texto = re.sub(r"(/macros/s/)[A-Za-z0-9_-]{8,}", r"\1***", texto)
    texto = re.sub(r"(calendar/ical/)[^\s/]+(/private-)[^\s/]+", r"\1***\2***", texto)
    texto = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "***@***", texto)
    texto = re.sub(r"\+\d[\d ]{8,16}\d", "***", texto)             # teléfonos: +591 7123 4567
    texto = re.sub(r"(?<!\d)\d{8,11}(?!\d)", "***", texto)            # 71234567
    return texto


def ultimas_lineas(n=120) -> str:
    ruta = poderes.CARPETA / "rojo.log"
    try:
        return "\n".join(ruta.read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError:
        return "(todavía no hay rojo.log)"


def copiar(texto: str) -> bool:
    if not poderes.EN_WINDOWS:
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(texto)
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"Get-Content -Raw -Encoding UTF8 '{f.name}' | Set-Clipboard"], capture_output=True)
        return r.returncode == 0
    finally:
        os.unlink(f.name)


def informe(resultados=None) -> str:
    resultados = resultados if resultados is not None else revisar()
    texto = "\n".join([
        f"Informe de Rojo · versión {version()} · {datetime.datetime.now():%d/%m/%Y %H:%M}",
        f"{platform.platform()} · Python {sys.version.split()[0]}", "",
        tabla(resultados), "", "Últimas líneas de rojo.log:", ultimas_lineas()])
    texto = tachar(texto)
    carpeta = poderes.documentos() / "Rojo"
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "Informe de Rojo.txt").write_text(texto, encoding="utf-8")
    donde = "Lo guardé en Documentos, carpeta Rojo, como «Informe de Rojo»"
    if copiar(texto):
        return f"Listo, copié el informe: pégalo en el chat con Control V. {donde}. Las claves van tachadas."
    return f"{donde}. Ábrelo, revísalo y mándalo. Las claves van tachadas."


# ---------------------------------------------------------------- novedades
def novedades(cuantas=2) -> str:
    v = version()
    lista = [f"En la versión {n}: {NOVEDADES[n]}" for n in sorted(NOVEDADES, reverse=True) if n <= v][:cuantas]
    return " ".join(lista) or "Por ahora nada nuevo."


def para_el_saludo() -> str:
    """Una vez por versión: «Me actualicé a la versión 32: …». Devuelve '' si ya lo dijo."""
    v = version()
    vista = poderes.config().get("version_vista")
    if vista is None:
        vista = PRIMERA_CON_NOVEDADES - 1               # nunca contó novedades: desde la primera que las tiene
    if not v or v <= vista:
        return ""
    poderes.guardar_config(version_vista=v)
    titulares = [TITULARES[n] for n in sorted(TITULARES, reverse=True) if vista < n <= v][:2]
    if not titulares:
        return ""
    return f"Me actualicé a la versión {v}. {' '.join(titulares)} Si quieres saber más, dime: ¿qué hay de nuevo?"


# ---------------------------------------------------------------- frases
def preguntar(t: str):
    t = " ".join(t.split())
    if re.fullmatch(r"(rojo )?(copia|copiame|manda|mandame|dame|genera|generame|saca|sacame)\s+(el |un |tu |mi )?"
                    r"(informe|reporte)( de (rojo|errores|fallas|diagnostico|la falla))?( por favor)?", t) or \
            re.search(r"\b(reporte|informe) de (errores|fallas|rojo)\b", t):
        return informe()
    if re.search(r"\b(diagnostico|haz(te)? un (diagnostico|chequeo)|revisate|chequeate|que (te )?falta configurar|"
                 r"todo esta bien configurado)\b", t) or \
            re.fullmatch(r"(rojo )?(estas bien|como estas funcionando|funcionas bien|todo bien contigo)", t):
        return diagnostico()
    if re.search(r"\b(que hay de nuevo|novedades|que (cosas )?nuevas (puedes|sabes) hacer|que aprendiste|"
                 r"que tienes de nuevo)\b", t):
        return novedades()
    return None
