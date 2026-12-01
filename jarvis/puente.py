"""
Rojo y el puente de Google (puente.gs, que vive en TU cuenta de Google).

Con el puente conectado (jarvis.bat, opción 15):
- La agenda se lee al instante (sin el retraso de la dirección iCal) y Rojo puede crear, mover y borrar eventos
  (mover y borrar, solo después de que le digas que sí).
- Puede leer tus correos de Gmail (solo leer: nunca manda ni borra correos).
- «Rojo de bolsillo» (tu celular) usa el mismo puente.

La dirección del puente y su clave secreta se guardan solo en config.json (en esta carpeta).
"""

import datetime
import json
import re
import secrets
import time
import urllib.request

import poderes

CARPETA_CODIGO = poderes.CARPETA / "puente.gs"
SIN_PUENTE = "Para {} necesito el puente de Google: jarvis punto bat, opción 15."
VERSION_ESPERADA = 3            # la de puente.gs: si el de tu cuenta es más viejo, Rojo te pide actualizarlo
SOLO_LEEN = {"hola", "agenda", "buscar_evento", "correos"}      # se pueden repetir sin peligro si Google falla
_cache = {}
PENDIENTE = {}          # el cambio que Rojo te preguntó si confirmas (mover o borrar), por 3 minutos
ELIGIENDO = {}          # cuando encontró varios eventos y te preguntó cuál


def datos():
    return poderes.config().get("puente") or {}


def conectado() -> bool:
    d = datos()
    return bool(d.get("url") and d.get("clave"))


def _enviar(url, cuerpo, timeout=30):
    # Google responde con una redirección: urllib la sigue sola (y la vuelve GET, como hace falta).
    pedido = urllib.request.Request(url, data=json.dumps(cuerpo).encode(), method="POST",
                                    headers={"Content-Type": "text/plain;charset=utf-8", "User-Agent": "rojo"})
    with urllib.request.urlopen(pedido, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def llamar(accion: str, **campos):
    d = datos()
    if not conectado():
        raise RuntimeError("El puente de Google no está conectado (jarvis.bat, opción 15).")
    cuerpo = {"accion": accion, "clave": d["clave"], **campos}
    reintentar = accion in SOLO_LEEN or (accion == "contactos" and "guardar" not in campos)
    try:
        respuesta = _enviar(d["url"], cuerpo)
    except (OSError, ValueError):                 # sin red un momento, o Google respondió a medias
        if not reintentar:
            raise
        time.sleep(1.5)
        respuesta = _enviar(d["url"], cuerpo)
    if not respuesta.get("ok"):
        raise RuntimeError(respuesta.get("error") or "El puente no respondió bien.")
    return respuesta


def _amable(hacer):
    """Si Google no responde, Rojo lo dice en vez de quedarse callado."""
    try:
        return hacer()
    except Exception as e:
        return f"No pude hablar con tu cuenta de Google: {str(e)[:100]}"


def probar(url: str) -> str:
    """Abre la dirección como lo haría Chrome y dice en palabras qué está mal ('' si responde bien)."""
    import urllib.error
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "rojo"}), timeout=30) as r:
            codigo, texto = r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        codigo, texto = e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return f"No hay conexión con Google ({str(e)[:80]}). Revisa tu internet."
    try:
        if json.loads(texto).get("puente") == "Rojo":
            return ""
    except ValueError:
        pass
    t = texto.lower()
    if "dopost" in t or "doget" in t or "función de secuencia" in t or "script function" in t:
        return ("Google no encuentra el código del puente: en el proyecto, pega el código, guárdalo (Ctrl + S) y haz "
                "Implementar > Administrar implementaciones > lápiz > Versión: Nueva versión > Implementar.")
    if "accounts.google" in t or "servicelogin" in t or "iniciar sesi" in t or "sign in" in t or codigo in (401, 403):
        return ("Google pide iniciar sesión: el puente no quedó abierto para Rojo. En Implementar > Administrar "
                "implementaciones > lápiz, pon «Ejecutar como: Yo» y «Quién tiene acceso: Cualquier usuario» "
                "(no «con cuenta de Google»), Versión: Nueva versión > Implementar.")
    if codigo == 404:
        return "Esa dirección no existe: copia otra vez la URL completa de la aplicación web (con el botón Copiar)."
    resumen = re.sub(r"<[^>]+>", " ", texto)
    return f"Google respondió algo raro (código {codigo}): {' '.join(resumen.split())[:150]}"


def conectar(url: str) -> str:
    """Primera vez: Rojo elige una clave secreta al azar, se la da al puente junto con tu clave de Groq
    (para el celular) y prueba que todo funcione."""
    import gratis
    url = (url or "").strip()
    if not url.startswith("https://script.google.com/") or not url.rstrip("/").endswith("/exec"):
        return "Esa no parece la dirección del puente: debe empezar con https://script.google.com/ y terminar en /exec."
    mismo = datos().get("url") == url and datos().get("clave")
    clave = datos()["clave"] if mismo else secrets.token_urlsafe(32)   # el mismo puente: tu celular sigue conectado
    cuerpo = {"accion": "configurar", "clave_nueva": clave, **claves_para_el_celular()}
    if mismo:
        cuerpo["clave"] = clave
    problema = probar(url)
    if problema:
        return problema
    try:
        respuesta = _enviar(url, cuerpo)
    except Exception as e:
        return f"No pude hablar con el puente: {str(e)[:120]}. Revisa que lo hayas implementado como aplicación web."
    if not respuesta.get("ok"):
        if "dueño" in str(respuesta.get("error")):
            return ("Ese puente ya tiene una clave de antes. En script.google.com, abre tu proyecto, entra a Configuración "
                    "del proyecto (el engranaje), borra la propiedad CLAVE y vuelve a intentarlo.")
        return f"El puente respondió: {respuesta.get('error')}"
    poderes.guardar_config(puente={"url": url, "clave": clave})
    try:
        llamar("hola")
        sincronizar_contactos()                            # tus contactos de WhatsApp, juntos con los del celular
    except Exception as e:
        return f"Guardé el puente, pero la prueba falló: {str(e)[:120]}"
    return "¡Listo! El puente de Google está conectado: agenda al instante, Gmail y tu celular."


VOZ_CELULAR = "iP95p4xoKVk53GtNz6dV"      # Chris, de ElevenLabs, si en la laptop no usas una de ElevenLabs


def claves_para_el_celular() -> dict:
    """Tus claves de Groq y ElevenLabs (y tu voz) para que el puente se las preste al celular sin dárselas."""
    import gratis
    claves = {"groq": gratis.leer_clave() or ""}
    archivo = poderes.CARPETA / "clave_elevenlabs.txt"
    if archivo.exists() and archivo.read_text(encoding="utf-8").strip():
        claves["eleven"] = archivo.read_text(encoding="utf-8").strip()
        c = poderes.config()
        claves["voz_eleven"] = c.get("voz") if c.get("motor") == "eleven" and c.get("voz") else VOZ_CELULAR
    return claves


def actualizar_claves() -> str:
    """Si cambias tu clave de Groq (opción 11) o de ElevenLabs (opción 5), el puente también la cambia."""
    if not conectado():
        return ""
    d = datos()
    try:
        r = _enviar(d["url"], {"accion": "configurar", "clave": d["clave"], "clave_nueva": d["clave"],
                               **claves_para_el_celular()})
    except Exception as e:
        return f"No pude pasarle la clave nueva al puente: {str(e)[:80]}"
    return "Tu celular también usa la clave nueva." if r.get("ok") else f"El puente respondió: {r.get('error')}"


actualizar_groq = actualizar_claves


# ---------------------------------------------------------------- órdenes desde el celular
ORDENES = {"activo": False}


def escuchar_ordenes(hacer, cada=10):
    """Cada 10 segundos le pregunta al puente si el celular dejó una orden («en la laptop, pon música»).
    hacer(texto) la cumple y devuelve lo que Rojo responde; la respuesta vuelve al celular."""
    import threading

    def vuelta():
        aviso_dado = False
        while ORDENES["activo"]:
            try:
                if conectado():
                    estado = {"version": poderes.CARPETA.joinpath("VERSION").read_text(encoding="utf-8").strip()}
                    for orden in llamar("orden_tomar", estado=estado).get("ordenes", []):
                        print(f"\n📱 Orden del celular: {orden['texto']}")
                        try:
                            respuesta = hacer(orden["texto"])
                        except Exception as e:
                            respuesta = f"No pude hacerlo: {str(e)[:100]}"
                        llamar("orden_responder", id=orden["id"], respuesta=respuesta or "Listo.")
                    aviso_dado = False
            except Exception as e:
                if not aviso_dado and "No conozco" not in str(e):      # «No conozco»: el puente es de antes
                    print(f"   (No pude revisar las órdenes del celular: {str(e)[:80]})")
                aviso_dado = True
            time.sleep(cada if not aviso_dado else 60)
    if not ORDENES["activo"]:
        ORDENES["activo"] = True
        threading.Thread(target=vuelta, daemon=True).start()


def sincronizar_contactos() -> dict:
    """Junta tus contactos de WhatsApp de la laptop y del celular: los dos lados quedan con todos."""
    if not conectado():
        return poderes.contactos()
    en_google = llamar("contactos").get("contactos") or {}
    locales = poderes.contactos()
    juntos = {**en_google, **locales}
    if juntos != locales:
        poderes.guardar_config(contactos=juntos)
    if juntos != en_google:
        llamar("contactos", guardar=juntos)
    return juntos


def sincronizar_de_fondo():
    import threading

    def hacer():
        try:
            actualizar_claves()                      # por si cambiaste una clave o el puente es nuevo
            sincronizar_contactos()
        except Exception as e:
            print(f"   (No pude juntar los contactos con el celular: {str(e)[:80]})")
    threading.Thread(target=hacer, daemon=True).start()


# ---------------------------------------------------------------- agenda
def _zona():
    return datetime.datetime.now().astimezone().tzinfo


def _inicio_del(dia: datetime.date) -> str:
    return datetime.datetime.combine(dia, datetime.time.min, _zona()).isoformat()


def _a_local(iso: str):
    return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()


def _fecha_de(ev: dict) -> datetime.date:
    if ev.get("todo_el_dia") and ev.get("fecha"):             # el puente la manda tal cual (sin líos de zona horaria)
        return datetime.date.fromisoformat(ev["fecha"])
    return _a_local(ev["inicio"]).date()


def eventos_entre(desde: datetime.date, dias=1):
    """[(fecha, 'HH:MM' o 'todo el día', título, inicio)] desde tu Google Calendar, al instante."""
    clave = (desde.isoformat(), dias)
    if clave in _cache and time.time() - _cache[clave][0] < 120:        # para no preguntarle a Google cada minuto
        return _cache[clave][1]
    eventos = []
    for ev in llamar("agenda", desde=_inicio_del(desde), dias=dias)["eventos"]:
        i = _a_local(ev["inicio"])
        if ev.get("todo_el_dia"):
            eventos.append((_fecha_de(ev), "todo el día", ev["titulo"], None))
        else:
            eventos.append((i.date(), i.strftime("%H:%M"), ev["titulo"], i))
    eventos.sort(key=lambda e: (e[0], "00:00" if e[1] == "todo el día" else e[1]))
    _cache[clave] = (time.time(), eventos)
    return eventos


def _cuando(ev: dict) -> str:
    i = _a_local(ev["inicio"])
    if ev.get("todo_el_dia"):
        f = _fecha_de(ev)
        return f"el {poderes.DIAS[f.weekday()]} {f.day}, todo el día"
    return f"el {poderes.DIAS[i.weekday()]} {i.day} a las {poderes.hora_hablada(i.strftime('%H:%M'))}"


def crear_evento(titulo, fecha, hora="", duracion_min=60):
    zona = _zona()
    dia = datetime.date.fromisoformat(fecha)
    if hora:
        inicio = datetime.datetime.combine(dia, datetime.time.fromisoformat(hora), zona)
        fin = inicio + datetime.timedelta(minutes=int(duracion_min or 60))
        r = llamar("crear_evento", titulo=titulo, inicio=inicio.isoformat(), fin=fin.isoformat())
    else:
        r = llamar("crear_evento", titulo=titulo, inicio=datetime.datetime.combine(dia, datetime.time(12), zona).isoformat(),
                   todo_el_dia=True)
    _cache.clear()
    return f"Listo, agendé «{titulo}» {_cuando(r['evento'])}."


# --- entender «el práctico de mañana a las 8»
DIA_RE = r"\b(hoy|pasado manana|manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b"
HORA_NUMEROS = {"una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9,
                "diez": 10, "once": 11, "doce": 12}
HORA_RE = (r"\b(?:a\s+)?(?:las?\s+)(\d{1,2}|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)"
           r"(?:\s*[:\s]\s*(\d{2})\b|\s+y\s+(media|cuarto|quince|treinta)|\s+(menos cuarto))?"
           r"(?:\s+(?:de|en|por)\s+la\s+(manana|tarde|noche))?(?:\s+(?:hrs?|horas))?\b")
MEDIODIA_RE = r"\b(al\s+)?(mediodia|medio dia|medianoche|media noche)\b"
PARTE_DEL_DIA = r"\b(en|de|por)\s+la\s+(manana|tarde|noche)\b"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
FECHA_RE = r"\b(\d{1,2})\s+de\s+(" + "|".join(MESES) + r"|setiembre)\b"
RELLENO = (r"\b(rojo|por favor|porfa|borra(me|lo)?|elimina(me|lo)?|quita(me|lo)?|cancela(me|lo)?|saca(me|lo)?|"
           r"mueve(me|lo)?|cambia(me|lo)?|reprograma(me|lo)?|pasa(me|lo)?|posterga(me|lo)?|adelanta(me|lo)?|"
           r"corre(me|lo)?|el|la|los|las|lo|un|una|de|del|mi|mis|a|al|en|para|que|tengo|tienes|agenda|calendario|porfavor|"
           r"evento|eventos|y|con|por)\b")
ORDINALES = {"primero": 0, "primer": 0, "primera": 0, "segundo": 1, "segunda": 1, "tercero": 2, "tercer": 2,
             "tercera": 2, "cuarto": 3, "cuarta": 3, "ultimo": -1, "ultima": -1}


def _dia(palabra: str, destino=False) -> datetime.date:
    hoy = datetime.date.today()
    if palabra == "hoy":
        return hoy
    if palabra == "manana":
        return hoy + datetime.timedelta(days=1)
    if palabra == "pasado manana":
        return hoy + datetime.timedelta(days=2)
    adelante = (poderes.DIAS_SIN_TILDE.index(palabra) - hoy.weekday()) % 7
    if destino and adelante == 0:                        # «muévelo al lunes» dicho un lunes: el que viene
        adelante = 7
    return hoy + datetime.timedelta(days=adelante)


def _horas(m) -> list:
    """Las horas que pudo querer decir, la más probable primero: «a las 3» -> 15:00 o 03:00."""
    h = HORA_NUMEROS.get(m.group(1)) or int(m.group(1))
    mi = int(m.group(2)) if m.group(2) else {"media": 30, "treinta": 30, "cuarto": 15, "quince": 15}.get(m.group(3), 0)
    if m.group(4):                                       # «a las ocho menos cuarto» = 7:45
        h, mi = (h - 1) % 24, 45
    parte = m.group(5)
    if h > 23 or mi > 59:
        return []
    if parte in ("tarde", "noche") and h < 12:
        h += 12
    elif parte in ("manana", "noche") and h == 12:      # «a las doce de la noche» = medianoche
        h = 0
    elif not parte and 1 <= h <= 5:
        return [f"{h + 12:02d}:{mi:02d}", f"{h:02d}:{mi:02d}"]
    elif not parte and 6 <= h <= 11:
        return [f"{h:02d}:{mi:02d}", f"{h + 12:02d}:{mi:02d}"]
    return [f"{h:02d}:{mi:02d}"]


def _leer_frase(texto: str, destino=False):
    """'el practico de hematologia de manana a las 8' -> ('practico hematologia', fecha de mañana, ['08:00', '20:00'])"""
    mh = re.search(HORA_RE, texto)
    horas = _horas(mh) if mh else []
    mm = None if mh else re.search(MEDIODIA_RE, texto)
    if mm:
        horas = ["12:00"] if "dia" in mm.group(2) else ["00:00"]
    resto = re.sub(PARTE_DEL_DIA, " ", re.sub(MEDIODIA_RE, " ", re.sub(HORA_RE, " ", texto)))
    md = re.search(DIA_RE, resto)
    dia = _dia(md.group(1), destino) if md else None
    mf = re.search(FECHA_RE, resto)                       # «el 5 de diciembre»
    if mf:
        mes = 9 if mf.group(2) == "setiembre" else MESES.index(mf.group(2)) + 1
        hoy = datetime.date.today()
        try:
            dia = datetime.date(hoy.year, mes, int(mf.group(1)))
            if dia < hoy - datetime.timedelta(days=60):
                dia = dia.replace(year=hoy.year + 1)
        except ValueError:
            pass
        resto = re.sub(FECHA_RE, " ", resto)
    resto = re.sub(RELLENO, " ", re.sub(DIA_RE, " ", resto))
    return " ".join(resto.split()), dia, horas


def _hora_de(ev):
    return None if ev.get("todo_el_dia") else _a_local(ev["inicio"]).strftime("%H:%M")


def _candidatos(palabras: str, dia=None, horas=()):
    campos = {}
    if dia:
        campos = {"desde": _inicio_del(dia), "hasta": _inicio_del(dia + datetime.timedelta(days=1))}
    if palabras:
        try:
            lista = llamar("buscar_evento", buscar=palabras, **campos)["eventos"]
        except RuntimeError as e:
            if "No encontré" not in str(e):
                raise
            lista = []
    elif dia:
        lista = llamar("agenda", **campos)["eventos"]
    else:
        return []
    if horas:
        lista = [e for e in lista if _hora_de(e) in horas]
    return lista


def _elegir(accion: str, lista, fecha="", hora="") -> str:
    """Con un solo evento, prepara el cambio y te pregunta. Con varios distintos, te pregunta cuál."""
    PENDIENTE.clear()
    ELIGIENDO.clear()
    if len(lista) > 1 and len({e["titulo"] for e in lista}) > 1:
        ELIGIENDO.update(accion=accion, lista=lista[:5], fecha=fecha, hora=hora, cuando=time.time())
        opciones = "; ".join(f"«{e['titulo']}», {_cuando(e)}" for e in lista[:5])
        return f"Encontré {len(lista)}: {opciones}. ¿Cuál? Dime su nombre, su día o «el primero»."
    ev = lista[0]
    PENDIENTE.update(accion=accion, id=ev["id"], en=ev["inicio"], titulo=ev["titulo"], cuando=time.time())
    if accion == "borrar":
        return f"¿Borro «{ev['titulo']}», {_cuando(ev)}? Di «sí» para confirmar."
    if not fecha and not hora:
        PENDIENTE.clear()
        return f"¿A qué día y hora muevo «{ev['titulo']}»?"
    actual = _a_local(ev["inicio"])
    dia = datetime.date.fromisoformat(fecha) if fecha else _fecha_de(ev)
    if ev.get("todo_el_dia"):                             # sigue siendo de todo el día: solo cambia la fecha
        PENDIENTE["inicio"] = datetime.datetime.combine(dia, datetime.time(12), actual.tzinfo).isoformat()
        return (f"¿Muevo «{ev['titulo']}» del {_cuando(ev)[3:]} al {poderes.DIAS[dia.weekday()]} {dia.day}, "
                "todo el día? Di «sí» para confirmar.")
    reloj = datetime.time.fromisoformat(hora) if hora else actual.time()
    nuevo = datetime.datetime.combine(dia, reloj, actual.tzinfo)
    PENDIENTE["inicio"] = nuevo.isoformat()
    return (f"¿Muevo «{ev['titulo']}» del {_cuando(ev)[3:]} al {poderes.DIAS[dia.weekday()]} {dia.day} a las "
            f"{poderes.hora_hablada(nuevo.strftime('%H:%M'))}? Di «sí» para confirmar.")


def preparar_cambio(accion: str, buscar: str, fecha: str = "", hora: str = "", dia: str = "") -> str:
    """Para el cerebro (Groq o Claude): busca el evento y te pregunta antes de moverlo o borrarlo."""
    if not conectado():
        return SIN_PUENTE.format("mover o borrar eventos")

    def hacer():
        palabras, dia_frase, horas = _leer_frase(poderes.limpiar(buscar or ""))
        cual = datetime.date.fromisoformat(dia) if dia else dia_frase
        lista = _candidatos(palabras, cual, horas)
        if not lista:
            return "No encontré ese evento en tu agenda."
        return _elegir(accion, lista, fecha, hora)
    return _amable(hacer)


def confirmar_cambio() -> str:
    if not PENDIENTE or time.time() - PENDIENTE["cuando"] > 180:
        PENDIENTE.clear()
        return "No tengo ningún cambio de agenda pendiente."
    d = dict(PENDIENTE)
    PENDIENTE.clear()
    _cache.clear()

    def hacer():
        if d["accion"] == "borrar":
            llamar("borrar_evento", id=d["id"], en=d["en"])
            return f"Listo, borré «{d['titulo']}» de tu agenda."
        r = llamar("mover_evento", id=d["id"], en=d["en"], inicio=d["inicio"])
        return f"Listo, moví «{d['titulo']}» al {_cuando(r['evento'])[3:]}."
    return _amable(hacer)


SI = (r"\b(si|sip|ok|okey|claro|correcto|dale|ya|de una|confirmo|confirmado|hazlo|borralo|muevelo|cambialo|adelante|"
      r"perfecto|listo|exacto|asi es|esta bien|bueno)\b")


def _es_si(t: str) -> bool:
    """«sí», «sí, bórralo», «dale nomás», «claro que sí, Rojo»... Un «¿qué?» o un «eso» sueltos NO son un sí."""
    t = re.sub(r"\b(rojo|por favor|porfa|nomas|no mas)\b", " ", t)
    t = re.sub(r"\bclaro que si\b", "claro si", t)
    if re.search(r"\bno\b", t) or not re.search(SI, t):
        return False
    return not re.sub(SI, " ", t).strip()


def _es_no(t: str) -> bool:
    t = " ".join(re.sub(r"\b(rojo|por favor|porfa)\b", " ", t).split())
    return bool(re.fullmatch(r"(no|nop|no gracias|mejor no|cancela|cancelalo|dejalo|olvidalo|no lo hagas|espera)", t))


def _elegido(t: str, lista):
    """Tu respuesta a «¿cuál?»: el evento que nombraste, o None."""
    for palabra, i in ORDINALES.items():
        if re.search(rf"(^|\b(el|la|lo)\s+){palabra}\b", t):
            return lista[i] if -len(lista) <= i < len(lista) else None
    palabras, dia, horas = _leer_frase(t)
    quedan = [e for e in lista
              if all(p in poderes.limpiar(e["titulo"]) for p in palabras.split())
              and (dia is None or _fecha_de(e) == dia)
              and (not horas or _hora_de(e) in horas)]
    return quedan[0] if len(quedan) == 1 and (palabras or dia or horas) else None


def orden(t: str):
    """Frases rápidas de agenda y Gmail (t ya viene limpia, sin tildes). Devuelve la respuesta o None."""
    t = " ".join(t.split())
    if PENDIENTE:
        if _es_si(t):
            return confirmar_cambio()
        PENDIENTE.clear()                                 # dijiste otra cosa: ese cambio ya no se hace
        if _es_no(t):
            return "Ok, no cambio nada."
    if ELIGIENDO:
        e = dict(ELIGIENDO)
        ELIGIENDO.clear()
        if time.time() - e["cuando"] < 180:
            if _es_no(t):
                return "Ok, no cambio nada."
            ev = _elegido(t, e["lista"])
            if ev:
                return _elegir(e["accion"], [ev], e["fecha"], e["hora"])

    if re.match(r"(rojo\s+)?(recuerdame|avisame)\b", t):
        return None                                       # «recuérdame borrar el evento…» es un recordatorio

    # «Borra el práctico de hematología de mi agenda», «elimina el evento de mañana a las 8»
    if re.search(r"\b(borra|borrame|elimina|eliminame|quita|quitame|cancela|cancelame|saca|sacame)\b", t) \
            and re.search(r"\b(agenda|calendario|evento|eventos)\b", t):
        if not conectado():
            return SIN_PUENTE.format("borrar eventos")
        palabras, dia, horas = _leer_frase(t)
        if not palabras and not dia:
            return "¿Qué evento borro? Dime su nombre o su día."
        return _amable(lambda: _elegir("borrar", lista) if (lista := _candidatos(palabras, dia, horas))
                       else "No encontré ese evento en tu agenda.")

    # «Mueve el práctico al viernes a las 10», «cambia la reunión de mañana a las 3 de la tarde»
    m = re.search(r"\b(mueve|muevelo|cambia|cambialo|reprograma|reprogramalo|pasa|pasalo|posterga|postergalo|adelanta|"
                  r"adelantalo|corre|correlo)\s+(?P<que>.+?)\s+(para|al|a)\s+(el\s+)?(?P<destino>"
                  r"(hoy|pasado manana|manana|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b.*|"
                  r"las?\s+(\d{1,2}|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)\b.*|"
                  r"(mediodia|medio dia|medianoche)\b.*)$", t)
    if m and conectado():
        palabras, dia, horas = _leer_frase(m.group("que"))
        if not palabras and not dia:
            return None
        _, nuevo_dia, nuevas_horas = _leer_frase(m.group("destino"), destino=True)
        fecha = nuevo_dia.isoformat() if nuevo_dia else ""
        hora = nuevas_horas[0] if nuevas_horas else ""
        try:
            lista = _candidatos(palabras, dia, horas)
        except Exception as e:
            return f"No pude hablar con tu cuenta de Google: {str(e)[:100]}"
        if not lista:
            return "No encontré ese evento en tu agenda." if re.search(r"\b(agenda|evento|calendario)\b", t) else None
        return _elegir("mover", lista, fecha, hora)

    # Gmail (solo leer)
    if re.search(r"\b(correos?|mails?|emails?|gmail|bandeja de entrada)\b", t):
        if re.search(r"\b(resume|resumeme|resumen|resumir)\b", t):
            return _amable(resumir_correos) if conectado() else SIN_PUENTE.format("leer tu Gmail")
        m = re.search(r"\b(lee(me)?|que dice|abre)\s+(el\s+)?(ultimo\s+)?(correo|mail|email)\b"
                      r"(\s+(de|del|sobre)\s+(la\s+|el\s+)?(?P<q>.+))?$", t)
        if m:
            return _amable(lambda: leer_correo(m.group("q") or "")) if conectado() \
                else SIN_PUENTE.format("leer tu Gmail")
        if re.search(r"\b(tengo|nuevos?|revisa|lee|leeme|sin leer|llego|llegaron|hay|algun|mis|importantes?)\b", t):
            m = re.search(r"\b(correos?|mails?|emails?)\s+(de|del|sobre)\s+(la\s+|el\s+)?(?P<q>.+)$", t)
            buscar = f"{m.group('q')} newer_than:14d" if m else ""
            if re.search(r"\bimportantes?\b", t):
                buscar = "is:unread is:important in:inbox"
            return _amable(lambda: correos(buscar)) if conectado() else SIN_PUENTE.format("leer tu Gmail")
    return None


# ---------------------------------------------------------------- Gmail
def _quien(de: str) -> str:
    return de.split("<")[0].strip().strip('"') or de


def correos(buscar: str = "", cuantos=5, detalle=False) -> str:
    lista = llamar("correos", buscar=buscar or "is:unread in:inbox", max=cuantos)["correos"]
    if not lista:
        if buscar == "is:unread is:important in:inbox":
            return "No tienes correos importantes sin leer."
        return "No tienes correos sin leer." if not buscar else "No encontré correos con eso."
    partes = []
    for i, c in enumerate(lista, 1):
        linea = f"{i}, de {_quien(c['de'])}: {c['asunto']}"
        if detalle:
            linea += f" ({c['resumen'][:200]})"
        partes.append(linea)
    importantes = buscar == "is:unread is:important in:inbox"
    cabeza = (f"Tienes {len(lista)} correo{'s' if len(lista) != 1 else ''} sin leer" if not buscar
              else f"Tienes {len(lista)} importante{'s' if len(lista) != 1 else ''} sin leer" if importantes
              else f"Encontré {len(lista)}")
    return cabeza + ". " + ". ".join(partes) + "."


def para_cerebro_correos(buscar: str = "") -> str:
    if not conectado():
        return SIN_PUENTE.format("leer tu Gmail")
    return _amable(lambda: correos(buscar, detalle=True))


def leer_correo(buscar: str = "") -> str:
    consulta = f"{buscar} in:inbox" if buscar else "in:inbox"
    lista = llamar("correos", buscar=consulta, max=1)["correos"]
    if not lista:
        return "No encontré ese correo."
    c = lista[0]
    return f"Correo de {_quien(c['de'])}, asunto: {c['asunto']}. Dice: {c['resumen'] or 'nada, viene vacío'}"


def resumir_correos() -> str:
    import estudio
    lista = llamar("correos", buscar="is:unread in:inbox", max=8)["correos"]
    if not lista:
        return "No tienes correos sin leer."
    texto = "\n".join(f"- De {c['de']} | {c['asunto']} | {c['resumen']}" for c in lista)
    return estudio.pensar("Resumes correos para leerlos en voz alta: breve, en español, sin listas ni markdown. "
                          "Di primero lo urgente o importante (de la universidad, pagos, citas).",
                          f"Correos sin leer:\n{texto}", 600)
