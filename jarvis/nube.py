"""
Cerebro en la nube: Claude (Anthropic).

Se activa solo si existe clave_claude.txt (jarvis.bat, opción 10). Con él, lo que
le dices a Jarvis (y tus recuerdos de memoria.json) viaja a Anthropic para que
Claude lo piense. Si no hay internet o la clave falla, Jarvis vuelve a Ollama.
"""

import datetime
from pathlib import Path

import poderes

CARPETA = Path(__file__).parent
ARCHIVO_CLAVE = CARPETA / "clave_claude.txt"      # privado: no se sube a GitHub
MAX_MENSAJES = 40                                  # luego empieza una conversación nueva

HERRAMIENTAS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 3},
    {"name": "poner_musica", "description": "Pone una canción, artista o tipo de música en YouTube Music.",
     "input_schema": {"type": "object", "properties": {"que": {"type": "string"}}, "required": ["que"]}},
    {"name": "controlar_musica", "description": "Pausa/continúa, pasa a la siguiente o vuelve a la anterior canción. "
                                                "Para PARAR la música («stop», «para la música») usa controlar_pc con "
                                                "parar_musica.",
     "input_schema": {"type": "object", "properties": {
         "accion": {"type": "string", "enum": ["pausa", "siguiente", "anterior"]}}, "required": ["accion"]}},
    {"name": "volumen", "description": "Sube, baja o silencia el volumen de la laptop.",
     "input_schema": {"type": "object", "properties": {
         "accion": {"type": "string", "enum": ["subir", "bajar", "silencio"]}}, "required": ["accion"]}},
    {"name": "abrir", "description": "Abre un programa (Word, Excel, calculadora, Chrome...) o una app del usuario "
                                     "(Rachas, Val Q, Bitácora, BilleFlash, Diario, Focus Flow, Gmail, YouTube).",
     "input_schema": {"type": "object", "properties": {"que": {"type": "string"}}, "required": ["que"]}},
    {"name": "agenda", "description": "Lee los eventos del Google Calendar del usuario de un día o de la semana.",
     "input_schema": {"type": "object", "properties": {
         "dia": {"type": "string", "description": "hoy, mañana, pasado mañana, esta semana, o un día: el lunes, "
                                                  "el miércoles..."}}, "required": ["dia"]}},
    {"name": "crear_evento", "description": "Agrega un evento al Google Calendar del usuario (se abre ya escrito "
                                            "y el usuario le da Guardar). Calcula tú la fecha exacta.",
     "input_schema": {"type": "object", "properties": {
         "titulo": {"type": "string"},
         "fecha": {"type": "string", "description": "AAAA-MM-DD"},
         "hora": {"type": "string", "description": "HH:MM en 24 horas; vacío si es todo el día"},
         "duracion_min": {"type": "integer"}}, "required": ["titulo", "fecha"]}},
    {"name": "clima", "description": "Clima actual y de hoy en una ciudad.",
     "input_schema": {"type": "object", "properties": {"ciudad": {"type": "string"}}, "required": ["ciudad"]}},
    {"name": "recordatorio", "description": "Avisa al usuario con voz dentro de unos minutos.",
     "input_schema": {"type": "object", "properties": {
         "minutos": {"type": "number"}, "que": {"type": "string"}}, "required": ["minutos", "que"]}},
    {"name": "recordar", "description": "Guarda para siempre un dato del usuario (examen, gustos, personas...).",
     "input_schema": {"type": "object", "properties": {"dato": {"type": "string"}}, "required": ["dato"]}},
    {"name": "olvidar", "description": "Borra los recuerdos que contengan ese texto.",
     "input_schema": {"type": "object", "properties": {"dato": {"type": "string"}}, "required": ["dato"]}},
    {"name": "apagar_laptop", "description": "Programa el apagado o reinicio de la laptop. Úsalo solo si lo pide claramente.",
     "input_schema": {"type": "object", "properties": {
         "minutos": {"type": "number"}, "reiniciar": {"type": "boolean"}}, "required": ["minutos"]}},
    {"name": "cerrar", "description": "Cierra una ventana o pestaña: la música, Word, YouTube... "
                                      "Con 'eso' o 'la pestaña' cierra lo último que se abrió.",
     "input_schema": {"type": "object", "properties": {"que": {"type": "string"}}, "required": ["que"]}},
    {"name": "mis_apps", "description": "Lo de hoy en las apps del usuario: racha, hábitos, gastos, estudio, diario "
                                        "o sus pagos fijos. app: todas, valq, bitacora, billeflash, focusflow, midiario, "
                                        "pagos, o semana (cómo le fue en los últimos 7 días).",
     "input_schema": {"type": "object", "properties": {"app": {"type": "string"}}, "required": ["app"]}},
    {"name": "controlar_pc", "description": "Acciones en la laptop: minimizar_todo (mostrar el escritorio), "
                                            "captura_pantalla, bloquear, subir_volumen, bajar_volumen, silenciar, "
                                            "pausar_musica, siguiente_cancion, cancion_anterior, cerrar_lo_ultimo.",
     "input_schema": {"type": "object", "properties": {"accion": {"type": "string", "enum": [
         "minimizar_todo", "captura_pantalla", "bloquear", "subir_volumen", "bajar_volumen", "silenciar",
         "pausar_musica", "parar_musica", "siguiente_cancion", "cancion_anterior", "cerrar_lo_ultimo"]}},
         "required": ["accion"]}},
    {"name": "whatsapp", "description": "Deja un mensaje de WhatsApp escrito para un contacto (NO lo envía). "
                                        "Después el usuario dice «envíalo».",
     "input_schema": {"type": "object", "properties": {"para": {"type": "string", "description": "a quién: mamá, Juan..."},
                                                       "mensaje": {"type": "string"}}, "required": ["para", "mensaje"]}},
    {"name": "enviar_whatsapp", "description": "Envía el mensaje de WhatsApp que se dejó listo. Solo si el usuario lo confirma.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "guardar_contacto", "description": "Guarda el número de WhatsApp de un contacto.",
     "input_schema": {"type": "object", "properties": {"nombre": {"type": "string"}, "numero": {"type": "string"}},
                      "required": ["nombre", "numero"]}},
    {"name": "mis_apuntes", "description": "Busca en los PDFs y apuntes de estudio del usuario y devuelve los "
                                          "fragmentos que sirven (con archivo y página). Úsalo cuando pregunte por sus "
                                          "apuntes, sus PDFs o una materia que estudia.",
     "input_schema": {"type": "object", "properties": {"pregunta": {"type": "string"}}, "required": ["pregunta"]}},
    {"name": "examen_de_mis_apuntes", "description": "Empieza un examen oral con preguntas sacadas de los apuntes.",
     "input_schema": {"type": "object", "properties": {"tema": {"type": "string"}, "cantidad": {"type": "integer"}},
                      "required": ["tema"]}},
    {"name": "escribir_en_word", "description": "Escribe un texto dentro del Word abierto (donde está el cursor).",
     "input_schema": {"type": "object", "properties": {"texto": {"type": "string"}}, "required": ["texto"]}},
    {"name": "documento_word", "description": "Redacta y crea un documento de Word sobre un tema (con_apuntes=true para "
                                              "usar los PDFs de estudio del usuario).",
     "input_schema": {"type": "object", "properties": {"tema": {"type": "string"}, "con_apuntes": {"type": "boolean"}},
                      "required": ["tema"]}},
    {"name": "tabla_excel", "description": "Crea una tabla de Excel para lo que pida el usuario (notas, gastos, horario...).",
     "input_schema": {"type": "object", "properties": {"descripcion": {"type": "string"}}, "required": ["descripcion"]}},
    {"name": "anotar_en_excel", "description": "Agrega una fila a la hoja de Excel abierta (o a la última tabla creada).",
     "input_schema": {"type": "object", "properties": {"texto": {"type": "string"}}, "required": ["texto"]}},
    {"name": "modo", "description": "Activa un modo: estudio (abre Focus Flow y avisa si se distrae), examen (estudio + "
                                    "cuenta regresiva + preguntas de sus apuntes), buenas_noches (lo de mañana, cierra "
                                    "la música y apaga la pantalla) o normal (apaga el modo).",
     "input_schema": {"type": "object", "properties": {
         "cual": {"type": "string", "enum": ["estudio", "examen", "buenas_noches", "normal"]},
         "tema": {"type": "string", "description": "tema del examen (opcional)"}}, "required": ["cual"]}},
    {"name": "ver_pantalla", "description": "Mira la pantalla de la laptop y responde. SOLO si el usuario pide que mires "
                                            "su pantalla («¿qué hay en mi pantalla?», «¿qué dice esto?»).",
     "input_schema": {"type": "object", "properties": {"pregunta": {"type": "string"}}, "required": ["pregunta"]}},
    {"name": "buscar_archivos", "description": "Busca archivos en la laptop por su nombre (Escritorio, Documentos, "
                                               "Descargas, Imágenes, OneDrive) y los numera para abrirlos.",
     "input_schema": {"type": "object", "properties": {
         "que": {"type": "string", "description": "palabras del nombre del archivo"},
         "tipo": {"type": "string", "description": "pdf, word, excel, powerpoint, foto, video, audio o vacío"}},
         "required": ["que"]}},
    {"name": "abrir_archivo", "description": "Abre uno de los archivos de la última búsqueda, por su número.",
     "input_schema": {"type": "object", "properties": {"numero": {"type": "integer"}}, "required": ["numero"]}},
    {"name": "mover_evento", "description": "Prepara mover un evento de la agenda a otra fecha u hora (necesita el "
                                            "puente de Google). Devuelve una pregunta de confirmación: léela tal cual.",
     "input_schema": {"type": "object", "properties": {
         "buscar": {"type": "string", "description": "palabras del título del evento"},
         "dia": {"type": "string", "description": "fecha AAAA-MM-DD en que está ahora el evento (opcional)"},
         "fecha": {"type": "string", "description": "nueva fecha AAAA-MM-DD (vacío = la misma)"},
         "hora": {"type": "string", "description": "nueva hora HH:MM en 24 horas (vacío = la misma)"}},
         "required": ["buscar"]}},
    {"name": "borrar_evento", "description": "Prepara borrar un evento de la agenda (necesita el puente de Google). "
                                             "Devuelve una pregunta de confirmación: léela tal cual.",
     "input_schema": {"type": "object", "properties": {
         "buscar": {"type": "string", "description": "palabras del título del evento"},
         "dia": {"type": "string", "description": "fecha AAAA-MM-DD del evento (opcional)"}},
         "required": ["buscar"]}},
    {"name": "confirmar_cambio_agenda", "description": "Hace el cambio de agenda pendiente. SOLO si el usuario acaba de "
                                                       "decir que sí a la pregunta de confirmación.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "correos", "description": "Lee Gmail (solo leer): los correos sin leer, o los que coincidan con una búsqueda "
                                       "de Gmail (por ejemplo «from:universidad» o «examen newer_than:7d»), con un trocito "
                                       "de cada uno.",
     "input_schema": {"type": "object", "properties": {"buscar": {"type": "string", "description": "vacío = sin leer"}}}},
    {"name": "cancelar_apagado", "description": "Cancela un apagado programado.",
     "input_schema": {"type": "object", "properties": {}}},
]


def leer_clave():
    try:
        return ARCHIVO_CLAVE.read_text(encoding="utf-8").strip() or None
    except FileNotFoundError:
        return None


def modelo():
    return poderes.config().get("modelo_claude", "claude-opus-5-5")


class Nube:
    def __init__(self, personalidad, leer_memoria, recordar, olvidar):
        import anthropic
        self.anthropic = anthropic
        self.cliente = anthropic.Anthropic(api_key=leer_clave(), timeout=60, max_retries=1)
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
        }
        self.mensajes = []

    def _sistema(self):
        quien = poderes.nombre() or "el usuario"
        return (f"{self.personalidad}\n\nLe hablas a {quien}. Vive en {poderes.ciudad()}. "
                "Tienes herramientas para controlar su laptop, su música, su agenda y para buscar en internet: "
                "úsalas cuando sirvan, sin pedir permiso para cosas simples. Para datos actuales "
                "(noticias, precios, resultados, horarios) busca en internet antes de responder. "
                "Al usar resultados de internet, resume con tus palabras, sin enlaces ni citas.")

    def _contexto(self):
        """Lo que cambia cada vez va en el mensaje del usuario, para no romper la caché del sistema."""
        recuerdos = "\n".join(f"- ({m['fecha']}) {m['dato']}" for m in self.leer_memoria()) or "(nada todavía)"
        dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        ahora = datetime.datetime.now()
        return (f"[Ahora: {dias[ahora.weekday()]} {ahora:%d/%m/%Y %H:%M}. "
                f"Lo que recuerdas del usuario:\n{recuerdos}]\n\n")

    def responder(self, texto: str) -> str:
        if len(self.mensajes) > MAX_MENSAJES:
            self.mensajes = []                       # conversación nueva (no se recorta la anterior)
        self.mensajes.append({"role": "user", "content": self._contexto() + texto})
        for _ in range(8):
            extra = {}
            if modelo().startswith("claude-opus"):    # si Opus declina, Anthropic reintenta con otro modelo
                extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
            r = self.cliente.beta.messages.create(
                model=modelo(),
                max_tokens=16000,
                system=self._sistema(),
                tools=HERRAMIENTAS,
                output_config={"effort": poderes.config().get("esfuerzo_claude", "low")},
                messages=self.mensajes,
                **extra,
            )
            self.mensajes.append({"role": "assistant", "content": r.content})
            if r.stop_reason == "refusal":
                return "Con eso no te puedo ayudar."
            if r.stop_reason == "pause_turn":         # la búsqueda en internet sigue en curso
                continue
            pedidos = [b for b in r.content if b.type == "tool_use"]
            if not pedidos:
                return " ".join(b.text for b in r.content if b.type == "text").strip()
            resultados = []
            for p in pedidos:
                try:
                    salida = str(self.acciones[p.name](**(p.input or {})))
                    error = False
                except Exception as e:
                    salida, error = f"Error: {e}", True
                print(f"   [claude -> {p.name}{p.input} -> {salida[:80]}]")
                resultados.append({"type": "tool_result", "tool_use_id": p.id,
                                   "content": salida, "is_error": error})
            self.mensajes.append({"role": "user", "content": resultados})
        return "Me tomó demasiados pasos. ¿Me lo pides de otra forma?"


def guardar_clave():
    print("Conectar a Claude como cerebro de Jarvis (más inteligente, con internet).")
    print("  1. Entra a console.anthropic.com y crea tu cuenta.")
    print("  2. Settings > Billing: agrega saldo (es prepago: pagas solo lo que usas).")
    print("  3. Settings > API Keys > Create Key. Cópiala.")
    print("  La clave se guarda solo en esta carpeta. Déjala vacía para desconectar Claude.\n")
    clave = input("Clave de Claude: ").strip()
    if not clave:
        if ARCHIVO_CLAVE.exists():
            ARCHIVO_CLAVE.unlink()
        print("Claude desconectado. Jarvis usa el cerebro local.")
        return
    ARCHIVO_CLAVE.write_text(clave, encoding="utf-8")
    print("\nModelo: 1 = Opus 5.5 (el más inteligente, ~1 centavo por respuesta)")
    print("        2 = Haiku 5.5 (muy rápido y unas 40 veces más barato)")
    poderes.guardar_config(modelo_claude="claude-haiku-5-5" if input("Elige 1 o 2 [1]: ").strip() == "2"
                           else "claude-opus-5-5")
    print("Probando...")
    try:
        prueba = Nube("Eres Jarvis. Responde en una frase, en español.", lambda: [], str, str)
        print("Claude dice:", prueba.responder("Salúdame y dime que ya estás conectado."))
    except Exception as e:
        print(f"No funcionó: {e}")
