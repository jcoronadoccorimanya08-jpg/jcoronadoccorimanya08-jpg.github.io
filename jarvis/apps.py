"""
Tus apps en Rojo: Val Q, Bitácora, BilleFlash, Focus Flow y Mi Diario.

Cuando abres una de tus apps en Chrome de la laptop, la app le manda a Rojo el MISMO resumen que manda al
widget de Rachas (mismas reglas: Bitácora solo números, Mi Diario sin texto ni ánimo, BilleFlash sin montos
en modo discreto). Rojo lo guarda en apps.json (solo en esta carpeta, no se sube a GitHub) y te lo cuenta.
"""

import datetime
import json
import re
from pathlib import Path

CARPETA = Path(__file__).parent
ARCHIVO = CARPETA / "apps.json"
ORIGEN_APPS = "https://jcoronadoccorimanya08-jpg.github.io"   # solo tus apps pueden mandarle datos
NOMBRES = {"valq": "Val Q", "bitacora": "Bitácora", "billeflash": "BilleFlash",
           "focusflow": "Focus Flow", "midiario": "Mi Diario"}


def _leer():
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


PAGINA_CONECTAR = ORIGEN_APPS + "/rojo.html"   # un botón: Chrome le da permiso a tus 5 apps de hablar con Rojo


def guardar(texto: str):
    """Guarda un mensaje de una app. Devuelve "nuevo" (cambió algo), "igual" (el aviso de cada minuto)
    o False si no es de una app conocida."""
    try:
        dato = json.loads(texto)
    except json.JSONDecodeError:
        return False
    app = dato.get("app")
    if app not in NOMBRES or dato.get("v") != 1:
        return False
    clave = f"{app}:{dato.get('kind', 'widget')}"
    todo = _leer()
    antes = (todo.get(clave) or {}).get("dato")
    todo[clave] = {"recibido": datetime.datetime.now().isoformat(timespec="minutes"), "dato": dato}
    ARCHIVO.write_text(json.dumps(todo, ensure_ascii=False), encoding="utf-8")
    return "igual" if antes == dato else "nuevo"


def _hoy(app: str):
    """El resumen de HOY de una app (usa los días adelantados si el último es de ayer). (frame, recibido)."""
    guardado = _leer().get(f"{app}:widget")
    if not guardado:
        return None, None
    dato, hoy = guardado["dato"], datetime.date.today().isoformat()
    if dato.get("today") == hoy:
        return dato, guardado["recibido"]
    for frame in dato.get("ahead") or []:
        if frame.get("today") == hoy:
            return {**dato, **frame}, guardado["recibido"]
    return dato, guardado["recibido"]


def _hace(recibido: str):
    """' (lo último que vi es de las 3 de la tarde)' si el dato tiene más de 2 horas."""
    try:
        cuando = datetime.datetime.fromisoformat(recibido)
    except (TypeError, ValueError):
        return ""
    horas = (datetime.datetime.now() - cuando).total_seconds() / 3600
    if horas < 2:
        return ""
    if cuando.date() == datetime.date.today():
        return f" Ojo: es lo que vi a las {cuando:%H:%M}; ábrela para actualizar."
    return f" Ojo: es lo último que vi, del {cuando:%d/%m}; ábrela para actualizar."


def _dias(n):
    return f"{n} día" if n == 1 else f"{n} días"


def resumen_valq(f):
    partes = [f"Val Q: {_dias(f.get('streak', 0))} de racha, hoy vas en {f.get('todayPct', 0)} por ciento."]
    if f.get("todayWon"):
        partes.append("Ya ganaste el día.")
    elif f.get("need"):
        faltan = [c["n"] for c in f.get("core", []) if c.get("counts", True) and not c.get("done")]
        partes.append(f"Te faltan {f['need']} hábitos para ganar el día"
                      + (f": {', '.join(faltan[:4])}." if faltan else "."))
    if f.get("prize") and f["prize"].get("daysLeft") is not None:
        partes.append(f"Faltan {_dias(f['prize']['daysLeft'])} para tu premio.")
    return " ".join(partes)


def resumen_bitacora(f):
    # Solo números, como el widget: nunca nombres de hábitos.
    partes = [f"Bitácora: {_dias(f.get('streak', 0))} de racha, tu mejor es de {_dias(f.get('best', 0))}."]
    partes.append("Hoy ya marcaste todo." if f.get("todayDone") else
                  f"Hoy vas en {f.get('todayPct', 0)} por ciento; todavía te falta marcar.")
    if f.get("nextStep"):
        partes.append(f"Te faltan {_dias(f['nextStep'])} para el próximo {f.get('nextKind') or 'escalón'}.")
    return " ".join(partes)


def resumen_billeflash(f):
    moneda = "soles" if f.get("cur") == "PEN" else "bolivianos"
    partes = []
    if f.get("discreet") or f.get("spent") is None:
        partes.append(f"BilleFlash: hoy llevas el {f.get('usePct', 0)} por ciento de tu límite.")
    else:
        partes.append(f"BilleFlash: hoy gastaste {f['spent']:g} de {f.get('limit') or 0:g} {moneda}"
                      f" ({f.get('usePct', 0)} por ciento).")
        if f.get("antojos") is not None:
            partes.append(f"Para antojos te quedan {f['antojos']:g}.")
    if f.get("nextIn") is not None:
        partes.append(f"Faltan {_dias(f['nextIn'])} para la quincena.")
    if f.get("urgent"):
        partes.append(f"Lo urgente: {f['urgent']}.")
    return " ".join(partes)


def resumen_focusflow(f):
    partes = [f"Focus Flow: hoy estudiaste {f.get('focusMin', 0)} de {f.get('focusGoal', 0)} minutos"
              f" ({f.get('todayPct', 0)} por ciento), racha de {_dias(f.get('streak', 0))}."]
    if f.get("reviewsDue"):
        partes.append(f"Tienes {f['reviewsDue']} repasos pendientes.")
    if f.get("examIn") is not None:
        cuando = "hoy" if f["examIn"] == 0 else "mañana" if f["examIn"] == 1 else f"en {_dias(f['examIn'])}"
        partes.append(f"Tu próximo examen{(' de ' + f['examName']) if f.get('examName') else ''} es {cuando}.")
    return " ".join(partes)


def resumen_midiario(f):
    # Nunca el texto ni el ánimo: solo si escribiste y la racha.
    escrito = "hoy ya escribiste" if f.get("closedPct") is not None else "hoy todavía no escribiste"
    return f"Mi Diario: {_dias(f.get('streak', 0))} de racha, {escrito}."


RESUMENES = {"valq": resumen_valq, "bitacora": resumen_bitacora, "billeflash": resumen_billeflash,
             "focusflow": resumen_focusflow, "midiario": resumen_midiario}


def resumen(app: str):
    frame, recibido = _hoy(app)
    if not frame:
        return (f"Todavía no recibí nada de {NOMBRES[app]}. Te abro la página para conectar tus apps: "
                "toca el botón Conectar con Rojo y, cuando Chrome pregunte, dale Permitir. "
                "Después abre la app en Chrome de la laptop.")
    return RESUMENES[app](frame) + _hace(recibido)


def resumen_todas():
    partes = [resumen(a) for a in NOMBRES if _hoy(a)[0]]
    if not partes:
        return ("Todavía no recibí nada de tus apps. Te abro la página para conectarlas: toca el botón "
                "Conectar con Rojo y, cuando Chrome pregunte, dale Permitir. Es un solo permiso para las cinco.")
    return " ".join(partes)


def pagos(dias=7):
    guardado = _leer().get("billeflash:pagos")
    if not guardado:
        return "Todavía no recibí tus pagos de BilleFlash. Ábrela una vez en Chrome de la laptop."
    hoy = datetime.date.today()
    hasta = (hoy + datetime.timedelta(days=dias)).isoformat()
    lista = [p for p in guardado["dato"].get("list", []) if hoy.isoformat() <= (p.get("d") or "") <= hasta]
    if not lista:
        return f"No tienes pagos fijos en los próximos {dias} días."
    textos = []
    for p in lista:
        fecha = datetime.date.fromisoformat(p["d"])
        cuando = "hoy" if fecha == hoy else "mañana" if fecha == hoy + datetime.timedelta(days=1) \
            else f"el {fecha.day}/{fecha.month}"
        textos.append(f"{p.get('n', 'un pago')} {cuando}" + (f", {p['a']}" if p.get("a") else ""))
    return f"En los próximos {dias} días tienes {len(lista)} pago{'s' if len(lista) > 1 else ''}: " + \
        "; ".join(textos) + "."


# ---------------------------------------------------------------- tu semana
SEMANA = {"valq": ("Val Q", "ganaste {g} de {n} días"), "bitacora": ("Bitácora", "{g} de {n} días limpios"),
          "focusflow": ("Focus Flow", "llegaste a tu meta {g} de {n} días"),
          "billeflash": ("BilleFlash", "cerraste tu día {g} de {n} veces"),
          "midiario": ("Mi Diario", "escribiste {g} de {n} días")}


def _semana(app: str):
    """(días cumplidos, días con dato, resumen de hoy) de los últimos 7 días, o None."""
    frame, _ = _hoy(app)
    if not frame:
        return None
    hoy = datetime.date.today()
    desde = (hoy - datetime.timedelta(days=6)).isoformat()
    dias = [d for d in frame.get("days") or [] if desde <= str(d.get("d", "")) <= hoy.isoformat()]
    if not dias:
        return None
    return sum(1 for d in dias if d.get("w")), len(dias), frame


def resumen_semana(agenda=None) -> str:
    """«¿Cómo me fue esta semana?»: los últimos 7 días de cada app (solo números) y lo que viene."""
    partes, mejor = [], None
    for app, (nombre, molde) in SEMANA.items():
        datos = _semana(app)
        if not datos:
            continue
        g, n, frame = datos
        texto = f"{nombre}: {molde.format(g=g, n=n)}"
        semana = frame.get("week") if app == "valq" else None
        if semana and semana.get("goal"):
            texto += f" (en la semana {semana['n']} del ciclo llevas {semana['won']} de {semana['goal']} para ganarla)"
        partes.append(texto)
        if mejor is None or g / n > mejor[1]:
            mejor = (nombre, g / n)
    if not partes:
        return ("Todavía no recibí nada de tus apps. Ábrelas una vez en Chrome de la laptop "
                "(con el permiso de «Conectar mis apps») y te cuento tu semana.")
    texto = "En los últimos 7 días: " + "; ".join(partes) + "."
    if mejor and mejor[1] > 0:
        texto += f" Donde mejor te fue: {mejor[0]}."
    viene = []
    examen = (_hoy("focusflow")[0] or {})
    if examen.get("examIn") is not None:
        cuando = ("hoy" if examen["examIn"] == 0 else "mañana" if examen["examIn"] == 1
                  else f"en {_dias(examen['examIn'])}")
        viene.append(f"tu próximo examen{(' de ' + examen['examName']) if examen.get('examName') else ''} es {cuando}")
    if agenda:
        viene.append(f"en los próximos 7 días tienes {len(agenda)} evento{'s' if len(agenda) != 1 else ''} en tu agenda")
    if viene:
        texto += " Lo que viene: " + " y ".join(viene) + "."
    return texto


def preguntar(t: str):
    """Recibe la frase ya limpia (sin tildes). Devuelve la respuesta o None si no es sobre tus apps."""
    if re.search(r"\b(como me (fue|va)|como voy|que tal me fue|como estuvo|como va|que tal)\b.*\bsemana\b|"
                 r"\b(resumen|resumeme|balance)\b.*\bsemana\b|\bresumen semanal\b", t):
        try:
            import poderes
            agenda = [e for e in (poderes.eventos_entre(datetime.date.today(), 7) or []) if not e[2].startswith("⏰")]
        except Exception:
            agenda = None
        return resumen_semana(agenda)
    if re.search(r"\b(pagos?|que (tengo que )?pagar|cuentas por pagar)\b", t):
        return pagos(30 if "mes" in t else 7)
    if re.search(r"\b(mis apps|mis aplicaciones|resumen de (mis )?apps|como van mis apps|como voy hoy|mis rachas)\b", t):
        return resumen_todas()
    if re.search(r"\bval ?q\b|\bvalq\b|\bhabitos de hoy\b|\bque me falta (para ganar|hoy)\b", t):
        return resumen("valq")
    if "bitacora" in t:
        return resumen("bitacora")
    if re.search(r"billeflash|cuanto (he )?gaste|mis gastos|cuanta plata|cuanto me queda|antojos|quincena", t):
        return resumen("billeflash")
    if re.search(r"(focus|cuanto estudie|minutos (de estudio|estudie)|mi arbolito|repasos|proximo examen|"
                 r"cuando es mi examen)", t) and not re.search(r"\b(abre|abrir|inicia|empieza)\b", t):
        return resumen("focusflow")
    if "diario" in t and re.search(r"racha|escribi|como va|como voy", t):
        return resumen("midiario")
    if re.search(r"\bmi racha\b|\bcomo va mi racha\b", t):
        return resumen_todas()
    return None


def conectadas():
    """Para la pantalla: cada app y la hora de su último resumen ('' si nunca le habló a Rojo)."""
    todo = _leer()
    lista = []
    for app, nombre in NOMBRES.items():
        recibido = (todo.get(f"{app}:widget") or {}).get("recibido", "")
        try:
            cuando = datetime.datetime.fromisoformat(recibido)
            hora = f"{cuando:%H:%M}" if cuando.date() == datetime.date.today() else f"{cuando:%d/%m}"
        except ValueError:
            hora = ""
        lista.append({"app": nombre, "hora": hora})
    return lista
