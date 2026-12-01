"use strict";
/*
 * Rojo de bolsillo: el asistente de la laptop, ahora en el celular.
 *
 * La agenda, el Gmail, los contactos y el cerebro (Groq) pasan por el puente de Google de la persona
 * (puente.gs, en SU cuenta). En este celular solo se guarda, con el prefijo «rojo-movil.»: la conexión con
 * el puente (dirección y clave), el nombre, la ciudad, los ajustes y lo que pida recordar. El código no tiene
 * ningún dato personal. Otras conexiones: Open-Meteo y la estación del aeropuerto (clima) y el dictado de Chrome.
 */

const VERSION = "1.4";
const PUENTE_ESPERADO = 3;          // la versión de puente.gs que esta app necesita
const SOLO_LEEN = new Set(["hola", "agenda", "buscar_evento", "correos", "groq"]);
const PREFIJO = "rojo-movil.";
const RAIZ = new URL("../", location.href);
const MODELOS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b", "llama-3.1-8b-instant"];
const BUSCADORES = ["groq/compound-mini", "groq/compound"];
const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const DIAS_SIN = ["domingo", "lunes", "martes", "miercoles", "jueves", "viernes", "sabado"];
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
  "noviembre", "diciembre"];
const APPS = [["val q", "val-quirurgico/", "Val Q"], ["val quirurgico", "val-quirurgico/", "Val Q"],
  ["valq", "val-quirurgico/", "Val Q"], ["bitacora", "Bitacora/", "Bitácora"], ["billeflash", "BilleFlash/", "BilleFlash"],
  ["bille flash", "BilleFlash/", "BilleFlash"], ["mi diario", "diario/", "Mi Diario"], ["diario", "diario/", "Mi Diario"],
  ["focus flow", "focus-flow/", "Focus Flow"], ["focus", "focus-flow/", "Focus Flow"], ["pomodoro", "focus-flow/", "Focus Flow"]];
const ESTACIONES = { cochabamba: "SLCB", "santa cruz": "SLVR", "la paz": "SLLP", "el alto": "SLLP", sucre: "SLAL",
  tarija: "SLTJ", oruro: "SLOR", potosi: "SLPO", lima: "SPJC", arequipa: "SPQU", cusco: "SPZO", trujillo: "SPRU" };
const NUBES = { SKC: "despejado", CLR: "despejado", NSC: "despejado", CAVOK: "despejado", NCD: "despejado",
  FEW: "casi despejado", SCT: "parcialmente nublado", BKN: "mayormente nublado", OVC: "nublado" };
const NO_ES_LUGAR = /^(la (manana|tarde|noche|calle|semana)|el (dia|fin de semana|camino)|un rato|una hora|casa|mi casa|la u|la universidad)$/;
const NUMEROS = { un: 1, uno: 1, una: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9,
  diez: 10, quince: 15, veinte: 20, treinta: 30, cuarenta: 40, sesenta: 60 };
const QUE_PUEDO = "En el celular puedo leerte tu agenda y agendar, mover o borrar eventos (siempre te pregunto " +
  "antes), ponerte recordatorios que te suenan en el celular, leerte tus correos de Gmail, decirte el clima y la " +
  "hora, dejarte mensajes de WhatsApp listos, ponerte música, abrir tus apps, buscar en internet, armar tablas en " +
  "Google Sheets y conversar. Y si Rojo está prendido en tu laptop, le paso tus órdenes: «en la laptop, pon música», " +
  "«en la laptop, abre Word» o «¿está prendida mi laptop?».";

const VOCES_ELEVEN = [["iP95p4xoKVk53GtNz6dV", "Chris"], ["bIHbv24MWmeRgasZH58o", "Will"],
  ["TX3LPaxmHKxFdv7VOQHJ", "Liam"], ["JBFqnCBsd6RMkjVDRZzb", "George"]];
const NOVEDADES_13 = "En la versión 1.3 hablo con tu voz de ElevenLabs, la misma de la laptop (se elige en Ajustes), y " +
  "puedo darle órdenes a tu laptop: dime «en la laptop, pon música» o «¿está prendida mi laptop?». ";
const NOVEDADES = NOVEDADES_13 + "En la versión 1.2 corregí detalles: un «¿qué?» ya no cuenta como «sí» al borrar un evento y " +
  "«buenas noches» pasada la medianoche te dice lo del día que empieza. En la 1.1: velocidad de mi voz en Ajustes, " +
  "correos importantes, lo de mañana en la noche y vuelvo a intentar si Google falla un momento.";

// ------------------------------------------------------------------ guardado (solo «rojo-movil.»)
const almacen = {
  leer(clave, porDefecto) {
    try {
      const v = localStorage.getItem(PREFIJO + clave);
      return v === null ? porDefecto : JSON.parse(v);
    } catch {
      return porDefecto;
    }
  },
  guardar(clave, valor) {
    try { localStorage.setItem(PREFIJO + clave, JSON.stringify(valor)); } catch { /* sin espacio: no pasa nada */ }
  },
  borrar(clave) {
    try { localStorage.removeItem(PREFIJO + clave); } catch { /* nada */ }
  },
};
const conexion = () => {
  const c = almacen.leer("conexion", null);
  return c && c.u && c.k ? c : null;
};
const asistente = () => almacen.leer("asistente", "") || "Rojo";
const ciudad = () => almacen.leer("ciudad", "") || "Cochabamba";
const nombreCorto = () => {
  const n = almacen.leer("nombre", "");
  return n ? n[0].toUpperCase() + n.slice(1) : "";
};

// ------------------------------------------------------------------ texto
function limpiar(texto) {
  return (texto || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/[^\w\s:]/g, " ").replace(/\s+/g, " ").trim();
}
/** Como limpiar(), pero sin cambiar el largo: sirve para recortar lo dicho tal cual (con tildes). */
function alinear(texto) {
  return texto.split("").map((c) => {
    const b = c.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
    return b.length === 1 && /[a-z0-9_:\s]/.test(b) ? b : " ";
  }).join("");
}
const dosDigitos = (n) => String(n).padStart(2, "0");
const isoDia = (d) => `${d.getFullYear()}-${dosDigitos(d.getMonth() + 1)}-${dosDigitos(d.getDate())}`;
function deIsoDia(s) {
  const [a, m, d] = String(s).split("-").map(Number);
  return new Date(a, m - 1, d);
}
function hoyLocal() {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
}
function sumarDias(d, n) {
  const x = new Date(d);
  x.setDate(x.getDate() + n);
  return x;
}
function horaHablada(h, m) {
  const parte = h === 0 ? "de la noche" : h < 12 ? "de la mañana" : h === 12 ? "del mediodía" : h < 19 ? "de la tarde" : "de la noche";
  return `${h % 12 || 12}${m ? ":" + dosDigitos(m) : ""} ${parte}`;
}
function horaActual(d = new Date()) {
  const h12 = d.getHours() % 12 || 12;
  return `${h12 === 1 ? "Es la" : "Son las"} ${horaHablada(d.getHours(), d.getMinutes())}.`;
}
const sinMarkdown = (t) => String(t || "").replace(/[*#`]+/g, "").replace(/\n{2,}/g, "\n").trim();
const mayuscula = (t) => (t ? t[0].toUpperCase() + t.slice(1) : t);

// ------------------------------------------------------------------ el puente de Google
class SinPuente extends Error {}

async function puente(accion, campos = {}) {
  const c = conexion();
  if (!c) throw new SinPuente("Sin puente");
  const reintentar = SOLO_LEEN.has(accion) || (accion === "contactos" && !campos.guardar);
  let datos;
  for (let intento = 0; ; intento++) {
    try {
      const respuesta = await fetch(c.u, { method: "POST", body: JSON.stringify({ accion, clave: c.k, ...campos }),
        signal: AbortSignal.timeout(45000) });
      try {
        datos = await respuesta.json();
      } catch {
        throw new Error("Tu puente de Google no respondió bien. En la laptop, revisa que esté implementado como aplicación web.");
      }
      break;
    } catch (e) {
      if (!reintentar || intento >= 1) {
        throw e.message && e.message.startsWith("Tu puente") ? e : new Error("No pude hablar con tu cuenta de Google. Revisa tu internet.");
      }
      await new Promise((listo) => setTimeout(listo, 1500));      // Google falló un momento: otra vez
    }
  }
  if (!datos.ok) {
    if (String(datos.error || "").startsWith("No conozco")) {
      throw new Error("Tu puente de Google es de una versión anterior: en la laptop abre jarvis.bat, opción 15, para actualizarlo.");
    }
    if (datos.error === "Clave incorrecta.") {
      throw new Error("La clave de tu puente cambió: en la laptop di «Rojo, conecta mi celular» y vuelve a escanear el código.");
    }
    throw new Error(datos.error || "Tu puente de Google no respondió bien.");
  }
  return datos;
}

// ------------------------------------------------------------------ pantalla
const $ = (id) => document.getElementById(id);
let estadoActual = "esperando";
const ETIQUETAS = { esperando: "Toca para hablar", escuchando: "Te escucho…", pensando: "Pensando…",
  hablando: "Toca para callarme", error: "Algo falló" };

function estado(cual) {
  estadoActual = cual;
  document.body.dataset.estado = cual;
  $("estado").textContent = ETIQUETAS[cual] || "";
}
function mostrarTu(texto) {
  $("tu").textContent = texto || "…";
}
function mostrarRojo(texto) {
  $("rojo").textContent = texto;
}
function limpiarAcciones() {
  $("acciones").replaceChildren();
}
/** Abre un enlace (WhatsApp, música, apps). Si el celular no deja abrirlo solo, queda el botón para tocarlo. */
function ofrecerEnlace(url, etiqueta) {
  const a = document.createElement("a");
  a.className = "boton";
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener";
  a.textContent = etiqueta;
  $("acciones").appendChild(a);
  try {
    const ventana = window.open(url, "_blank");
    if (ventana) ventana.opener = null;
  } catch { /* lo abre con el botón */ }
}
let temporizadorAviso = null;
function aviso(texto, ms = 6000) {
  const caja = $("aviso");
  caja.textContent = texto;
  caja.classList.remove("oculto");
  clearTimeout(temporizadorAviso);
  temporizadorAviso = setTimeout(() => caja.classList.add("oculto"), ms);
}

// ------------------------------------------------------------------ voz: oír y hablar
const Reconocedor = window.SpeechRecognition || window.webkitSpeechRecognition;
let reconociendo = null;

function escuchar() {
  return new Promise((resolver) => {
    if (!Reconocedor) {
      resolver(null);
      return;
    }
    const rec = new Reconocedor();
    rec.lang = "es-BO";
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    let final = "";
    let listo = false;
    const terminar = (texto) => {
      if (listo) return;
      listo = true;
      reconociendo = null;
      resolver(texto);
    };
    rec.onresult = (e) => {
      let parcial = "";
      for (const r of e.results) {
        if (r.isFinal) final += r[0].transcript;
        else parcial += r[0].transcript;
      }
      mostrarTu(final || parcial);
    };
    rec.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        aviso("Chrome no me deja usar el micrófono. Cuando te pregunte, toca «Permitir». Si ya dijiste que no: " +
          "Ajustes del celular → Apps → Chrome → Permisos → Micrófono.", 12000);
      } else if (e.error === "network") {
        aviso("El dictado necesita internet.");
      }
      terminar(final);
    };
    rec.onend = () => terminar(final);
    reconociendo = rec;
    try {
      rec.start();
    } catch {
      terminar("");
    }
  });
}

let callado = false;
function voces() {
  return ("speechSynthesis" in window ? speechSynthesis.getVoices() : []).filter((v) => /^es([-_]|$)/i.test(v.lang));
}
/** La voz guardada: «eleven:ID» (la de ElevenLabs, por el puente) o el nombre de una voz del celular. */
function vozGuardada() {
  const guardada = almacen.leer("voz", "");
  if (guardada) return guardada;
  const info = almacen.leer("puente-info", {});
  return info.voz ? `eleven:${info.voz_eleven || VOCES_ELEVEN[0][0]}` : "";
}
function vozElegida() {
  const lista = voces();
  const guardada = almacen.leer("voz", "");
  return lista.find((v) => v.name === guardada) || lista.find((v) => /es[-_](US|MX|419)/i.test(v.lang))
    || lista.find((v) => /es[-_]ES/i.test(v.lang)) || lista[0] || null;
}
let audioActual = null;
let avisoVoz = false;
function callar() {
  callado = true;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (audioActual) audioActual.pause();
}
async function hablarEleven(texto, id) {
  const r = await puente("voz", { texto: texto.slice(0, 1200), voz: id });
  await new Promise((listo, fallo) => {
    const audio = new Audio(`data:audio/mpeg;base64,${r.audio}`);
    audioActual = audio;
    audio.playbackRate = Number(almacen.leer("velocidad", 1.05)) || 1.05;
    audio.onended = audio.onpause = () => { audioActual = null; listo(); };
    audio.onerror = () => fallo(new Error("el celular no pudo reproducir el audio"));
    audio.play().catch(fallo);
  });
}
async function hablar(texto) {
  if (!almacen.leer("voz-alta", true) || !texto) return;
  callado = false;
  const guardada = vozGuardada();
  if (guardada.startsWith("eleven:") && conexion()) {
    try {
      await hablarEleven(texto, guardada.slice(7));
      return;
    } catch (e) {
      const motivo = /no tiene tu clave/.test(e.message)
        ? "tu puente todavía no tiene tu clave de ElevenLabs: en la laptop abre jarvis.bat, opción 15"
        : e.message;
      if (!avisoVoz) aviso(`No pude usar la voz de ElevenLabs (${motivo}). Por ahora uso la del celular.`, 12000);
      avisoVoz = true;
      if (callado) return;
    }
  }
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const voz = vozElegida();
  const frases = texto.replace(/\s+/g, " ").split(/(?<=[.!?…:;])\s+/).filter((f) => f.trim());
  for (const frase of frases) {
    if (callado) break;
    await new Promise((listo) => {
      const u = new SpeechSynthesisUtterance(frase);
      u.lang = voz ? voz.lang : "es-US";
      if (voz) u.voice = voz;
      u.rate = Number(almacen.leer("velocidad", 1.05)) || 1.05;
      const fin = setTimeout(listo, 3000 + frase.length * 110);       // por si el celular no avisa que terminó
      u.onend = u.onerror = () => { clearTimeout(fin); listo(); };
      speechSynthesis.speak(u);
    });
  }
}

// ------------------------------------------------------------------ la conversación
let ocupado = false;
const historial = [];

async function decir(respuesta) {
  mostrarRojo(respuesta);
  estado("hablando");
  await hablar(respuesta);
  if (estadoActual === "hablando") estado("esperando");
}

async function turno(texto) {
  mostrarTu(texto);
  limpiarAcciones();
  mostrarRojo("…");
  estado("pensando");
  let respuesta;
  try {
    respuesta = await responder(texto);
  } catch (e) {
    respuesta = e instanceof SinPuente
      ? "Para eso necesito conectarme con tu laptop: en la laptop dile a Rojo «conecta mi celular» y escanea el código."
      : (e && e.message) || "Algo falló. Inténtalo otra vez.";
  }
  await decir(respuesta);
}

async function conversar() {
  ocupado = true;
  try {
    for (let vuelta = 0; vuelta < 8; vuelta++) {
      estado("escuchando");
      mostrarTu("");
      const texto = await escuchar();
      if (texto === null) {
        aviso("Este navegador no entiende voz. Usa Chrome, o escríbeme abajo.");
        break;
      }
      if (!texto.trim()) break;
      if (/^(gracias|eso es todo|nada mas|listo|chau|ya esta)\b/.test(limpiar(texto))) {
        mostrarTu(texto);
        await decir("Cuando quieras.");
        break;
      }
      await turno(texto);
      if (!almacen.leer("seguir", true) || callado) break;
    }
  } finally {
    ocupado = false;
    if (estadoActual !== "hablando") estado("esperando");
  }
}

async function responder(texto) {
  const t = limpiar(texto);
  const pendiente = await cambioPendiente(t);
  if (pendiente) return pendiente;
  const rapido = await atajo(t, texto);
  if (rapido) return rapido;
  if (!conexion()) {
    return "Para pensar eso necesito conectarme con tu laptop: en la laptop dile a Rojo «conecta mi celular» y escanea el código.";
  }
  return cerebro(texto);
}

// ------------------------------------------------------------------ atajos (rápidos, sin la IA)
async function atajo(t, texto) {
  const ahora = new Date();
  // Lo que es para la laptop va primero: «en la laptop, pon música» no es música en el celular
  if (/\b(esta|sigue) (prendida|encendida|apagada) (mi|la) (laptop|computadora|compu)\b|\b(mi|la) (laptop|computadora|compu) (esta|sigue) (prendida|encendida|apagada)\b/.test(t)) {
    return laptopPrendida();
  }
  const orden = ordenParaLaptop(texto);
  if (orden) return enLaLaptop(orden);

  if (/\b(que hora es|que horas son|dime la hora|me dices la hora|tienes hora)\b/.test(t)) return horaActual(ahora);
  if (/\b(que dia es|que fecha es|a cuanto estamos|fecha de hoy)\b/.test(t)) {
    return `Hoy es ${DIAS[ahora.getDay()]} ${ahora.getDate()} de ${MESES[ahora.getMonth()]} de ${ahora.getFullYear()}.`;
  }
  if (/\bque (puedes|sabes) hacer\b|\bpara que sirves\b|\bque cosas haces\b/.test(t)) return QUE_PUEDO;
  if (/\b(que hay de nuevo|novedades|que aprendiste)\b/.test(t)) return NOVEDADES;

  const nombreSolo = t.replace(/\brojo\b/g, " ").replace(/\s+/g, " ").trim();
  const hora = ahora.getHours();
  if (/\b(me voy a dormir|me voy a acostar|me voy a la cama|vamos a dormir|hora de dormir|modo (buenas )?noches?)\b/.test(t)
      || (/^(buenas noches)( (entonces|ya|chau|nos vemos))?$/.test(nombreSolo) && (hora >= 21 || hora < 4))) {
    return buenasNoches();
  }
  if (/^(buen(os|as)? dias|buen dia)( (que tal|como estas))?$/.test(nombreSolo)) return buenosDias();

  const mensaje = whatsappDe(texto);
  if (mensaje) return whatsapp(mensaje.para, mensaje.mensaje);
  const contacto = contactoDe(texto);
  if (contacto) return guardarContacto(contacto.nombre, contacto.numero);

  const recordatorio = recordatorioDe(texto);
  if (recordatorio) return recordatorio;

  if (/\b(agenda|calendario|eventos|pendientes)\b|que tengo (hoy|manana|pasado|esta semana|la semana|el (lunes|martes|miercoles|jueves|viernes|sabado|domingo))|tengo algo (hoy|manana)|mis clases/.test(t)
      && !/\b(agrega|anota|crea|pon|ponme|agendame|programa|borra|elimina|quita|cancela|mueve|cambia|pasa|reprograma|abre)\b/.test(t)) {
    return leerAgenda(t);
  }
  const correo = await correosDe(t);
  if (correo) return correo;

  if (/\b(clima|temperatura|llover|llueve|lluvia|calor|frio)\b|que tiempo hace|como esta el tiempo/.test(t)) {
    const m = t.match(/\ben\s+([a-z ]+)$/);
    const lugar = m && !NO_ES_LUGAR.test(m[1].trim()) ? m[1].trim() : ciudad();
    const detalle = /llover|llueve|lluvia|pronostico|mas tarde|manana|en la tarde|en la noche|va a hacer|mas informacion|detalle/.test(t);
    return clima(lugar, detalle);
  }

  if (/\b(pon|ponme|reproduce|toca|quiero escuchar)\b/.test(t)
      && /\b(musica|cancion|canciones|playlist|album|lofi|en youtube|en spotify)\b/.test(t)) {
    const al = alinear(texto);
    const m = /\b(pon|ponme|reproduce|toca|quiero escuchar)\b\s*/.exec(al);
    const que = texto.slice(m.index + m[0].length)
      .replace(/\b(m[uú]sica|la canci[oó]n|el tema|canciones|una playlist|en youtube( music)?|en spotify)\b/gi, " ")
      .replace(/^\s*de\s+/i, "").replace(/\s+/g, " ").trim().replace(/[.!?]+$/, "");
    return musica(/^para\s/i.test(que) ? `música ${que}` : que || "música para estudiar");
  }

  const app = APPS.find(([clave]) => new RegExp(`\\b${clave}\\b`).test(t));
  if (app && /\b(abre|abreme|abrir|entra a|entrar a|ve a|llevame a|muestrame)\b/.test(t)) return abrirApp(app[0]);

  const consulta = pideBusqueda(t);
  if (consulta && conexion()) return buscarEnInternet(consulta);
  return null;
}

// ------------------------------------------------------------------ órdenes a la laptop (por el puente)
const LAPTOP = "(laptop|computadora|compu|pc)";
const VERBOS_ORDEN = { abra: "abre", ponga: "pon", cierre: "cierra", apague: "apaga", busque: "busca", suba: "sube",
  baje: "baja", pause: "pausa", reproduzca: "reproduce", muestre: "muestra", escriba: "escribe", anote: "anota",
  haga: "haz", lea: "lee", bloquee: "bloquea", reinicie: "reinicia", cancele: "cancela", silencie: "silencia" };
/** «En la laptop, pon música» / «dile a la laptop que abra Word» / «abre Word en la laptop» -> la orden. */
function ordenParaLaptop(texto) {
  const original = texto.normalize("NFC");
  const al = alinear(original);
  let m = new RegExp(`^\\s*(rojo\\s+)?(en|a)\\s+(la|mi)\\s+${LAPTOP}\\b[\\s,:]*`).exec(al)
    || new RegExp(`^\\s*(rojo\\s+)?(dile|pidele|mandale|ordenale)\\s+a\\s+(la|mi)\\s+${LAPTOP}\\s+(que\\s+)?`).exec(al);
  let orden = m ? original.slice(m[0].length) : null;
  if (!orden) {
    m = new RegExp(`\\s+(en|desde)\\s+(la|mi)\\s+${LAPTOP}\\s*$`).exec(al.replace(/[\s.!?]+$/, (x) => " ".repeat(x.length)));
    if (m) orden = original.slice(0, m.index);
  }
  orden = (orden || "").replace(/^[\s,:¿¡]+|[\s.!?]+$/g, "");
  // «dile que abra Word» -> «abre Word»
  orden = orden.replace(/^(\S+)/, (v) => VERBOS_ORDEN[limpiar(v)] || v);
  return orden.length > 1 ? mayuscula(orden) : null;
}
const viva = (laptop) => Boolean(laptop && Date.now() - laptop.vista < 75000);
function hace(ms) {
  const min = Math.round((Date.now() - ms) / 60000);
  if (min < 2) return "hace un momento";
  if (min < 60) return `hace ${min} minutos`;
  const horas = Math.round(min / 60);
  return horas < 24 ? `hace ${horas} hora${horas === 1 ? "" : "s"}` : `el ${new Date(ms).getDate()}`;
}
async function laptopPrendida() {
  const { laptop } = await puente("laptop");
  if (viva(laptop)) return "Sí, Rojo está prendido en tu laptop y me escucha. Dime «en la laptop, …» y lo hago allá.";
  return laptop ? `No: la última vez que vi a Rojo en tu laptop fue ${hace(laptop.vista)}.`
    : "No veo a Rojo en tu laptop. Prende la laptop y Rojo, y pregúntame otra vez.";
}
async function enLaLaptop(orden) {
  if (!conexion()) throw new SinPuente("Sin puente");
  const { laptop } = await puente("laptop");
  if (!viva(laptop)) {
    return `Rojo no está prendido en tu laptop${laptop ? ` (lo vi por última vez ${hace(laptop.vista)})` : ""}. ` +
      "Prende la laptop y Rojo, y pídemelo otra vez.";
  }
  const { id } = await puente("orden_dejar", { texto: orden });
  mostrarRojo(`Se lo pasé a tu laptop: «${orden}». Esperando…`);
  for (let i = 0; i < 30; i++) {
    await new Promise((listo) => setTimeout(listo, 2000));
    const r = await puente("orden_ver", { id });
    if (r.respuesta) return `Tu laptop dice: ${r.respuesta}`;
  }
  return "Se lo pasé a tu laptop, pero todavía no contesta. Si tarda, revisa que Rojo esté prendido allá.";
}

function pideBusqueda(t) {
  let m = t.match(/\b(busca|buscame|investiga|googlea|averigua)\b(\s+en\s+(internet|google|la web))?\s+(.*)/);
  if (m && m[4].trim()) return m[4].trim();
  m = t.match(/\ben internet\b\s*(.*)/);
  return m && m[1].trim() ? m[1].trim() : null;
}

// ------------------------------------------------------------------ agenda
function queDia(t) {
  t = t.replace(/\b(en|de|por) la (manana|tarde|noche)\b/g, " ");
  const hoy = hoyLocal();
  if (/semana/.test(t)) return [hoy, 7, "esta semana"];
  if (/pasado manana/.test(t)) return [sumarDias(hoy, 2), 1, "pasado mañana"];
  if (/\bmanana\b/.test(t)) return [sumarDias(hoy, 1), 1, "mañana"];
  for (let i = 0; i < 7; i++) {
    if (new RegExp(`\\b${DIAS_SIN[i]}\\b`).test(t)) {
      const adelante = (i - hoy.getDay() + 7) % 7;
      const fecha = sumarDias(hoy, adelante);
      return [fecha, 1, adelante === 0 ? "hoy" : `el ${DIAS[i]} ${fecha.getDate()}`];
    }
  }
  return [hoy, 1, "hoy"];
}
function fechaDe(ev) {
  if (ev.todo_el_dia && ev.fecha) return deIsoDia(ev.fecha);
  const d = new Date(ev.inicio);
  d.setHours(0, 0, 0, 0);
  return d;
}
function cuando(ev) {
  const f = fechaDe(ev);
  if (ev.todo_el_dia) return `el ${DIAS[f.getDay()]} ${f.getDate()}, todo el día`;
  const i = new Date(ev.inicio);
  return `el ${DIAS[f.getDay()]} ${f.getDate()} a las ${horaHablada(i.getHours(), i.getMinutes())}`;
}
/** «hoy a las 8:01 de la noche», «mañana a las 7 de la mañana», «el viernes 4 a las…» */
function cuandoCorto(ev) {
  const f = fechaDe(ev);
  const dias = Math.round((f - hoyLocal()) / 864e5);
  const dia = dias === 0 ? "hoy" : dias === 1 ? "mañana" : `el ${DIAS[f.getDay()]} ${f.getDate()}`;
  if (ev.todo_el_dia) return `${dia}, todo el día`;
  const i = new Date(ev.inicio);
  return `${dia} a las ${horaHablada(i.getHours(), i.getMinutes())}`;
}
async function eventos(desde, dias) {
  const r = await puente("agenda", { desde: desde.toISOString(), dias });
  return (r.eventos || []).sort((a, b) => new Date(a.inicio) - new Date(b.inicio));
}
function cosas(lista) {
  const partes = lista.slice(0, 3).map((ev) => {
    if (ev.todo_el_dia) return `todo el día, ${ev.titulo}`;
    const i = new Date(ev.inicio);
    return `a las ${horaHablada(i.getHours(), i.getMinutes())}, ${ev.titulo}`;
  });
  return partes.join("; ") + (lista.length > 3 ? `, y ${lista.length - 3} más` : "");
}
async function leerAgenda(t) {
  const [desde, dias, cual] = queDia(t);
  const lista = await eventos(desde, dias);
  if (!lista.length) {
    return dias === 1 ? `No tienes nada en tu calendario para ${cual}. Día libre.` : "No tienes nada en tu calendario esta semana.";
  }
  const partes = lista.map((ev) => {
    const f = fechaDe(ev);
    const dia = dias > 1 ? `el ${DIAS[f.getDay()]} ${f.getDate()}, ` : "";
    if (ev.todo_el_dia) return `${dia}todo el día, ${ev.titulo}`;
    const i = new Date(ev.inicio);
    return `${dia}a las ${horaHablada(i.getHours(), i.getMinutes())}, ${ev.titulo}`;
  });
  return `Para ${cual} tienes ${lista.length}: ${partes.join("; ")}.`;
}
async function crearEvento(datos) {
  if (!datos.titulo || !datos.fecha) return "Me falta el título o la fecha.";
  const ev = await agendar(datos);
  return `Listo, agendé «${datos.titulo}» ${cuando(ev)}.`;
}
async function agendar({ titulo, fecha, hora = "", duracion_min = 60, aviso_min }) {
  const dia = deIsoDia(fecha);
  const campos = { titulo };
  if (hora) {
    const [h, m] = String(hora).split(":").map(Number);
    const inicio = new Date(dia);
    inicio.setHours(h, m || 0, 0, 0);
    campos.inicio = inicio.toISOString();
    campos.fin = new Date(inicio.getTime() + (Number(duracion_min) || 60) * 60000).toISOString();
  } else {
    const inicio = new Date(dia);
    inicio.setHours(12, 0, 0, 0);
    campos.inicio = inicio.toISOString();
    campos.todo_el_dia = true;
  }
  if (aviso_min !== undefined && aviso_min !== null && aviso_min !== "") campos.aviso = Number(aviso_min);
  const r = await puente("crear_evento", campos);
  actualizarHoy();
  return r.evento;
}
async function recordatorio({ que, fecha = "", hora }) {
  if (!que || !hora) return "¿Qué te recuerdo y a qué hora?";
  const ev = await agendar({ titulo: `⏰ ${que}`, fecha: fecha || isoDia(new Date()), hora, duracion_min: 15, aviso_min: 0 });
  return `Listo, te aviso ${cuandoCorto(ev)}: ${que}. Queda en tu Google Calendar y te suena en el celular.`;
}
/** «Recuérdame en 20 minutos sacar la ropa» (lo demás lo entiende la IA). */
function recordatorioDe(texto) {
  const al = alinear(texto);
  const verbo = /\b(recuerdame|avisame)\b/.exec(al);
  if (!verbo) return null;
  const t = limpiar(texto);
  let minutos = null;
  let tiempo = /(dentro de |en )?\b(\d+|un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|quince|veinte|treinta|cuarenta|sesenta)\s+(minutos?|min|horas?)\b/.exec(al);
  if (/media hora/.test(t)) {
    minutos = 30;
    tiempo = /(dentro de |en )?media hora/.exec(al);
  } else if (tiempo) {
    const n = /^\d+$/.test(tiempo[2]) ? Number(tiempo[2]) : NUMEROS[tiempo[2]];
    minutos = tiempo[3].startsWith("hora") ? n * 60 : n;
  }
  if (!minutos || !tiempo || !conexion()) return null;
  let que = texto.slice(verbo.index + verbo[0].length);
  const desde = tiempo.index - (verbo.index + verbo[0].length);
  if (desde >= 0) que = que.slice(0, desde) + que.slice(desde + tiempo[0].length);
  que = que.replace(/^\s*(que|de|para)\s+/i, "").replace(/\s+/g, " ").trim().replace(/[.!?]+$/, "") || "lo que me pediste";
  const cuandoAvisar = new Date(Date.now() + minutos * 60000);
  return recordatorio({ que, fecha: isoDia(cuandoAvisar), hora: `${dosDigitos(cuandoAvisar.getHours())}:${dosDigitos(cuandoAvisar.getMinutes())}` });
}

// Mover y borrar: siempre pregunta antes; solo cambia si dices «sí».
let PENDIENTE = null;
let ELIGIENDO = null;
const ORDINALES = { primero: 0, primer: 0, primera: 0, segundo: 1, segunda: 1, tercero: 2, tercer: 2, tercera: 2,
  cuarto: 3, cuarta: 3, ultimo: -1, ultima: -1 };

function esSi(t) {
  // «sí», «sí, bórralo», «dale nomás», «claro que sí». Un «¿qué?» o un «eso» sueltos NO son un sí.
  t = t.replace(/\b(rojo|por favor|porfa|nomas|no mas)\b/g, " ").replace(/\bclaro que si\b/g, "claro si");
  const SI = /\b(si|sip|ok|okey|claro|correcto|dale|ya|de una|confirmo|confirmado|hazlo|borralo|muevelo|cambialo|adelante|perfecto|listo|exacto|asi es|esta bien|bueno)\b/g;
  if (/\bno\b/.test(t) || !t.match(SI)) return false;
  return !t.replace(SI, " ").trim();
}
function esNo(t) {
  t = t.replace(/\b(rojo|por favor|porfa)\b/g, " ").replace(/\s+/g, " ").trim();
  return /^(no|nop|no gracias|mejor no|cancela|cancelalo|dejalo|olvidalo|no lo hagas|espera)$/.test(t);
}
async function cambioPendiente(t) {
  if (PENDIENTE) {
    if (Date.now() - PENDIENTE.cuando < 180000 && esSi(t)) return confirmarCambio();
    PENDIENTE = null;
    if (esNo(t)) return "Ok, no cambio nada.";
  }
  if (ELIGIENDO) {
    const e = ELIGIENDO;
    ELIGIENDO = null;
    if (Date.now() - e.cuando < 180000) {
      if (esNo(t)) return "Ok, no cambio nada.";
      const ev = elegido(t, e.lista);
      if (ev) return elegir(e.accion, [ev], e.fecha, e.hora);
    }
  }
  return null;
}
function elegido(t, lista) {
  for (const [palabra, i] of Object.entries(ORDINALES)) {
    if (new RegExp(`(^|\\b(el|la|lo)\\s+)${palabra}\\b`).test(t)) return lista.at(i) || null;   // «el cuarto», no «y cuarto»
  }
  const palabras = t.replace(/\b(el|la|los|las|de|del|que|ese|esa|rojo)\b/g, " ").split(/\s+/).filter((p) => p.length > 2);
  if (!palabras.length) return null;
  const quedan = lista.filter((ev) => {
    const titulo = limpiar(ev.titulo) + " " + limpiar(cuando(ev));
    return palabras.every((p) => titulo.includes(p));
  });
  return quedan.length === 1 ? quedan[0] : null;
}
function elegir(accion, lista, fecha = "", hora = "") {
  PENDIENTE = null;
  ELIGIENDO = null;
  if (lista.length > 1 && new Set(lista.map((e) => e.titulo)).size > 1) {
    ELIGIENDO = { accion, lista: lista.slice(0, 5), fecha, hora, cuando: Date.now() };
    const opciones = lista.slice(0, 5).map((e) => `«${e.titulo}», ${cuando(e)}`).join("; ");
    return `Encontré ${lista.length}: ${opciones}. ¿Cuál? Dime su nombre, su día o «el primero».`;
  }
  const ev = lista[0];
  PENDIENTE = { accion, id: ev.id, en: ev.inicio, titulo: ev.titulo, cuando: Date.now() };
  if (accion === "borrar") return `¿Borro «${ev.titulo}», ${cuando(ev)}? Di «sí» para confirmar.`;
  if (!fecha && !hora) {
    PENDIENTE = null;
    return `¿A qué día y hora muevo «${ev.titulo}»?`;
  }
  const actual = new Date(ev.inicio);
  const dia = fecha ? deIsoDia(fecha) : fechaDe(ev);
  const nuevo = new Date(dia);
  if (ev.todo_el_dia) {
    nuevo.setHours(12, 0, 0, 0);
    PENDIENTE.inicio = nuevo.toISOString();
    return `¿Muevo «${ev.titulo}» del ${cuando(ev).slice(3)} al ${DIAS[dia.getDay()]} ${dia.getDate()}, todo el día? Di «sí» para confirmar.`;
  }
  if (hora) {
    const [h, m] = String(hora).split(":").map(Number);
    nuevo.setHours(h, m || 0, 0, 0);
  } else {
    nuevo.setHours(actual.getHours(), actual.getMinutes(), 0, 0);
  }
  PENDIENTE.inicio = nuevo.toISOString();
  return `¿Muevo «${ev.titulo}» del ${cuando(ev).slice(3)} al ${DIAS[dia.getDay()]} ${dia.getDate()} a las ` +
    `${horaHablada(nuevo.getHours(), nuevo.getMinutes())}? Di «sí» para confirmar.`;
}
async function prepararCambio(accion, { buscar = "", dia = "", fecha = "", hora = "" }) {
  const campos = {};
  if (dia) {
    const d = deIsoDia(dia);
    campos.desde = d.toISOString();
    campos.hasta = sumarDias(d, 1).toISOString();
  }
  let lista;
  if (buscar.trim()) {
    try {
      const r = await puente("buscar_evento", { buscar, ...campos });
      lista = r.eventos || (r.evento ? [r.evento] : []);
    } catch (e) {
      if (!/No encontré/.test(e.message)) throw e;
      lista = [];
    }
  } else if (dia) {
    lista = (await puente("agenda", campos)).eventos || [];
  } else {
    return "¿Qué evento? Dime su nombre o su día.";
  }
  if (!lista.length) return "No encontré ese evento en tu agenda.";
  return elegir(accion, lista, fecha, hora);
}
async function confirmarCambio() {
  if (!PENDIENTE || Date.now() - PENDIENTE.cuando > 180000) {
    PENDIENTE = null;
    return "No tengo ningún cambio de agenda pendiente.";
  }
  const d = PENDIENTE;
  PENDIENTE = null;
  if (d.accion === "borrar") {
    await puente("borrar_evento", { id: d.id, en: d.en });
    actualizarHoy();
    return `Listo, borré «${d.titulo}» de tu agenda.`;
  }
  const r = await puente("mover_evento", { id: d.id, en: d.en, inicio: d.inicio });
  actualizarHoy();
  return `Listo, moví «${d.titulo}» al ${cuando(r.evento).slice(3)}.`;
}

// ------------------------------------------------------------------ Gmail (solo leer)
const quien = (de) => String(de || "").split("<")[0].trim().replace(/^"|"$/g, "") || de;
async function correosDe(t) {
  if (!/\b(correos?|mails?|emails?|gmail|bandeja de entrada)\b/.test(t)) return null;
  if (/\b(resume|resumeme|resumen|resumir)\b/.test(t)) return resumirCorreos();
  let m = t.match(/\b(lee(me)?|que dice|abre)\s+(el\s+)?(ultimo\s+)?(correo|mail|email)\b(\s+(de|del|sobre)\s+(la\s+|el\s+)?(.+))?$/);
  if (m) return leerCorreo(m[9] || "");
  if (/\b(tengo|nuevos?|revisa|lee|leeme|sin leer|llego|llegaron|hay|algun|mis|importantes?)\b/.test(t)) {
    if (/\bimportantes?\b/.test(t)) return correos(IMPORTANTES);
    m = t.match(/\b(correos?|mails?|emails?)\s+(de|del|sobre)\s+(la\s+|el\s+)?(.+)$/);
    return correos(m ? `${m[4]} newer_than:14d` : "");
  }
  return null;
}
const IMPORTANTES = "is:unread is:important in:inbox";
async function correos(buscar = "", detalle = false) {
  const lista = (await puente("correos", { buscar: buscar || "is:unread in:inbox", max: 5 })).correos || [];
  if (!lista.length && buscar === IMPORTANTES) return "No tienes correos importantes sin leer.";
  if (!lista.length) return buscar ? "No encontré correos con eso." : "No tienes correos sin leer.";
  const partes = lista.map((c, i) => `${i + 1}, de ${quien(c.de)}: ${c.asunto}` + (detalle ? ` (${String(c.resumen || "").slice(0, 200)})` : ""));
  const cabeza = buscar === IMPORTANTES ? `Tienes ${lista.length} importante${lista.length === 1 ? "" : "s"} sin leer`
    : buscar ? `Encontré ${lista.length}` : `Tienes ${lista.length} correo${lista.length === 1 ? "" : "s"} sin leer`;
  return `${cabeza}. ${partes.join(". ")}.`;
}
async function leerCorreo(buscar = "") {
  const lista = (await puente("correos", { buscar: buscar ? `${buscar} in:inbox` : "in:inbox", max: 1 })).correos || [];
  if (!lista.length) return "No encontré ese correo.";
  const c = lista[0];
  return `Correo de ${quien(c.de)}, asunto: ${c.asunto}. Dice: ${c.resumen || "nada, viene vacío"}`;
}
async function resumirCorreos() {
  const lista = (await puente("correos", { buscar: "is:unread in:inbox", max: 8 })).correos || [];
  if (!lista.length) return "No tienes correos sin leer.";
  const texto = lista.map((c) => `- De ${c.de} | ${c.asunto} | ${c.resumen}`).join("\n");
  const msg = await pedirGroq([
    { role: "system", content: "Resumes correos para leerlos en voz alta: breve, en español, sin listas ni markdown. Di primero lo urgente o importante (de la universidad, pagos, citas)." },
    { role: "user", content: `Correos sin leer:\n${texto}` }]);
  return sinMarkdown(msg.content) || "No pude resumirlos esta vez.";
}

// ------------------------------------------------------------------ clima
async function json(url, ms = 12000) {
  const r = await fetch(url, { signal: AbortSignal.timeout(ms) });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
async function pronostico(lugar) {
  const geo = await json(`https://geocoding-api.open-meteo.com/v1/search?count=1&language=es&name=${encodeURIComponent(lugar)}`);
  if (!geo.results || !geo.results.length) return [null, null];
  const g = geo.results[0];
  const datos = await json("https://api.open-meteo.com/v1/forecast?timezone=auto&forecast_days=2" +
    `&latitude=${g.latitude}&longitude=${g.longitude}` +
    "&current=temperature_2m,precipitation,weather_code,cloud_cover&hourly=temperature_2m,precipitation_probability" +
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max");
  return [g.name, datos];
}
async function medirEstacion(lugar) {
  const codigo = ESTACIONES[limpiar(lugar)];
  if (!codigo) return null;
  const datos = await json(`https://aviationweather.gov/api/data/metar?ids=${codigo}&format=json`, 5000);
  if (!datos || !datos.length) return null;
  const obs = datos[0];
  let temp = obs.temp;
  if (temp === undefined || temp === null) {
    const m = / (M?\d{2})\/(M?\d{2})? /.exec(obs.rawOb || "");
    temp = m ? Number(m[1].replace("M", "-")) : null;
  }
  if (temp === null || temp === undefined) return null;
  const orden = ["SKC", "CLR", "NSC", "CAVOK", "NCD", "FEW", "SCT", "BKN", "OVC"];
  const capas = (obs.clouds || []).map((c) => c.cover).filter(Boolean);
  const peor = capas.length ? capas.reduce((a, b) => (orden.indexOf(b) > orden.indexOf(a) ? b : a)) : "CLR";
  let cielo = NUBES[peor] || "parcialmente nublado";
  const tiempo = obs.wxString || "";
  if (tiempo.includes("TS")) cielo += ", con tormenta";
  else if (/RA|DZ|SH/.test(tiempo)) cielo += tiempo.includes("DZ") || tiempo.startsWith("-") ? ", con llovizna" : ", con lluvia";
  else cielo += ", sin lluvia";
  return [Math.round(temp), cielo];
}
async function clima(lugar, detalle = false) {
  let nombreLugar;
  let datos;
  try {
    [nombreLugar, datos] = await pronostico(lugar);
  } catch {
    return "No pude ver el clima. Revisa tu internet.";
  }
  if (!datos) return `No encontré la ciudad ${lugar}.`;
  const ahora = datos.current;
  const dia = datos.daily;
  let medido = null;
  try {
    medido = await medirEstacion(lugar);
  } catch { /* sin la estación: se usa el pronóstico */ }
  let temp;
  let cielo;
  if (medido) {
    [temp, cielo] = medido;
  } else {
    temp = Math.round(ahora.temperature_2m);
    const nubes = ahora.cloud_cover ?? 50;
    cielo = nubes < 20 ? "despejado" : nubes < 60 ? "parcialmente nublado" : "nublado";
    cielo += (ahora.precipitation || 0) >= 0.2 ? ", con lluvia" : ", sin lluvia";
  }
  const partes = [`En ${nombreLugar} hay ${temp} grados, ${cielo}.`,
    `Hoy entre ${Math.round(dia.temperature_2m_min[0])} y ${Math.round(dia.temperature_2m_max[0])} grados.`];
  if (!detalle) return partes.join(" ");
  const horaActualTxt = String(ahora.time).slice(0, 13);
  const futuras = datos.hourly.time.map((t, i) => [t, datos.hourly.temperature_2m[i], datos.hourly.precipitation_probability[i]])
    .filter(([t]) => t.slice(0, 13) > horaActualTxt);
  for (const n of [1, 3]) {
    if (futuras.length >= n) {
      const [, tp, p] = futuras[n - 1];
      partes.push(`En ${n === 1 ? "una hora" : "tres horas"}, unos ${Math.round(tp)} grados, ${(p || 0) < 30 ? "sin lluvia" : `${p} por ciento de probabilidad de lluvia`}.`);
    }
  }
  const lluviosa = futuras.slice(0, 12).find(([, , p]) => (p || 0) >= 50);
  if (lluviosa) {
    const [h, m] = lluviosa[0].slice(11, 16).split(":").map(Number);
    partes.push(`Podría llover desde las ${horaHablada(h, m)}.`);
  } else {
    partes.push("No se espera lluvia en las próximas horas.");
  }
  partes.push(`Mañana, entre ${Math.round(dia.temperature_2m_min[1])} y ${Math.round(dia.temperature_2m_max[1])} grados, ` +
    `con ${dia.precipitation_probability_max[1]} por ciento de probabilidad de lluvia.`);
  return partes.join(" ");
}
async function climaManana(i = 1) {
  const [lugar, datos] = await pronostico(ciudad());
  const d = datos.daily;
  const lluvia = d.precipitation_probability_max[i] || 0;
  return `Mañana en ${lugar}, entre ${Math.round(d.temperature_2m_min[i])} y ${Math.round(d.temperature_2m_max[i])} grados, ` +
    (lluvia >= 30 ? `con ${lluvia} por ciento de probabilidad de lluvia.` : "sin lluvia.");
}

// ------------------------------------------------------------------ noche y mañana
async function buenasNoches() {
  const n = nombreCorto();
  const partes = [`Buenas noches${n ? ", " + n : ""}.`];
  const madrugada = new Date().getHours() < 5;           // a la 1 a. m., «mañana» es el día que empieza
  if (conexion()) {
    try {
      const lista = await eventos(sumarDias(hoyLocal(), madrugada ? 0 : 1), 1);
      partes.push(lista.length ? `Mañana tienes ${lista.length}: ${cosas(lista)}.` : "Mañana no tienes nada en tu agenda.");
    } catch { /* sin agenda */ }
  }
  try {
    partes.push(await climaManana(madrugada ? 0 : 1));
  } catch { /* sin clima */ }
  partes.push("Que descanses.");
  return partes.join(" ");
}
async function buenosDias() {
  const ahora = new Date();
  const n = nombreCorto();
  const partes = [`Buenos días${n ? ", " + n : ""}. ${horaActual(ahora)} Hoy es ${DIAS[ahora.getDay()]} ${ahora.getDate()} de ${MESES[ahora.getMonth()]}.`];
  try {
    partes.push(await clima(ciudad()));
  } catch { /* sin clima */ }
  if (conexion()) {
    try {
      const lista = await eventos(hoyLocal(), 1);
      partes.push(lista.length ? `Hoy tienes ${lista.length}: ${cosas(lista)}.` : "Hoy no tienes nada en tu agenda.");
    } catch { /* sin agenda */ }
  }
  return partes.join(" ");
}

// ------------------------------------------------------------------ WhatsApp, contactos, música y apps
function normalizarNumero(texto) {
  const digitos = String(texto || "").replace(/\D/g, "");
  if (digitos.length === 11 && /^(591|51)/.test(digitos)) return "+" + digitos;
  if (digitos.length === 8 && /^[67]/.test(digitos)) return "+591" + digitos;
  if (digitos.length === 9 && digitos[0] === "9") return "+51" + digitos;
  if (String(texto || "").trim().startsWith("+") && digitos.length >= 10 && digitos.length <= 15) return "+" + digitos;
  return null;
}
function numeroLegible(n) {
  if (n.startsWith("+591") && n.length === 12) return `+591 ${n.slice(4, 8)} ${n.slice(8)}`;
  if (n.startsWith("+51") && n.length === 12) return `+51 ${n.slice(3, 6)} ${n.slice(6, 9)} ${n.slice(9)}`;
  return n;
}
const nombreContacto = (texto) => limpiar(texto).replace(/^(a|al|para|de)\s+/, "").replace(/^(mi|mis)\s+/, "").trim();
function nombreBonito(texto) {
  const t = String(texto || "").trim().replace(/^\s*((a|al|para|de)\s+)?((mi|mis)\s+)?/i, "").replace(/^[\s.,:;¿?¡!]+|[\s.,:;¿?¡!]+$/g, "");
  return mayuscula(t);
}
function parecido(a, b) {
  const filas = Array.from({ length: a.length + 1 }, (_, i) => [i]);
  for (let j = 1; j <= b.length; j++) filas[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      filas[i][j] = Math.min(filas[i - 1][j] + 1, filas[i][j - 1] + 1, filas[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
  }
  return 1 - filas[a.length][b.length] / Math.max(a.length, b.length, 1);
}
let contactosGuardados = null;
let contactosCuando = 0;
async function contactos(fresco = false) {
  if (!fresco && contactosGuardados && Date.now() - contactosCuando < 600000) return contactosGuardados;
  contactosGuardados = (await puente("contactos")).contactos || {};
  contactosCuando = Date.now();
  return contactosGuardados;
}
async function buscarContacto(nombre) {
  const clave = nombreContacto(nombre);
  if (!clave || !conexion()) return null;
  const todos = await contactos();
  if (todos[clave]) return todos[clave];
  const parecidos = Object.keys(todos).filter((k) => k.startsWith(clave) || clave.startsWith(k));
  if (parecidos.length === 1) return todos[parecidos[0]];
  const mejor = Object.keys(todos).map((k) => [parecido(clave, k), k]).sort((x, y) => y[0] - x[0])[0];
  return mejor && mejor[0] >= 0.75 ? todos[mejor[1]] : null;
}
function whatsappDe(texto) {
  const original = texto.normalize("NFC");
  const m = /\b(mandale|manda|enviale|envia|escribele|escribe|dile)\s+(un\s+)?(mensaje\s+|whatsapp\s+|wasap\s+|wsp\s+)?(a|al|para)\s+(.+?)\s+(por (whatsapp|wasap)\s+)?(que|diciendo|dile que|:)\s*(\S.*)$/d.exec(alinear(original));
  if (!m) return null;
  const mensaje = original.slice(m.indices[9][0]).trim().replace(/\.+$/, "").trim();
  return { para: original.slice(m.indices[5][0], m.indices[5][1]), mensaje: mayuscula(mensaje) };
}
async function whatsapp(para, mensaje) {
  mensaje = String(mensaje || "").trim();
  if (!mensaje) return "¿Qué le digo?";
  let contacto = null;
  const numero = normalizarNumero(para);
  if (numero) contacto = { nombre: numeroLegible(numero), numero };
  else if (para) {
    try {
      contacto = await buscarContacto(para);
    } catch { /* sin puente: se elige en WhatsApp */ }
  }
  const texto = encodeURIComponent(mensaje);
  ofrecerEnlace(contacto ? `https://wa.me/${contacto.numero.replace("+", "")}?text=${texto}` : `https://wa.me/?text=${texto}`,
    "Abrir WhatsApp");
  if (contacto) return `Te dejé el mensaje para ${contacto.nombre} en WhatsApp: «${mensaje}». Solo dale enviar.`;
  const quienEs = nombreBonito(para);
  return `No tengo el número de ${quienEs || "esa persona"}: te abrí WhatsApp con el mensaje para que elijas a quién. ` +
    `Para la próxima, dime: guarda el número de ${quienEs || "tu contacto"}, y el número.`;
}
function contactoDe(texto) {
  const original = texto.normalize("NFC");
  const m = /\bguarda(r|me)?\s+(el\s+)?(numero|contacto|celular|telefono)\s+de\s+(.+?)\s*:?\s*(es\s+)?(\+?\d[\d\s-]{6,}\d)\W*$/d.exec(alinear(original));
  return m ? { nombre: original.slice(m.indices[4][0], m.indices[4][1]), numero: m[6] } : null;
}
async function guardarContacto(nombre, numero) {
  const n = normalizarNumero(numero);
  const clave = nombreContacto(nombre);
  if (!n || !clave) return "No entendí bien el número. Dímelo con todos sus dígitos, por ejemplo: guarda el número de mi mamá, 71234567.";
  const todos = { ...(await contactos(true)) };
  todos[clave] = { nombre: nombreBonito(nombre), numero: n };
  await puente("contactos", { guardar: todos });
  contactosGuardados = todos;
  return `Listo, guardé a ${nombreBonito(nombre)} con el número ${numeroLegible(n)}. Rojo en la laptop también lo tendrá.`;
}
function musica(que) {
  que = String(que || "").trim() || "música para estudiar";
  ofrecerEnlace(`https://music.youtube.com/search?q=${encodeURIComponent(que)}`, "Abrir YouTube Music");
  return `Te abrí YouTube Music con ${que}.`;
}
function abrirApp(cual) {
  const t = limpiar(cual);
  const app = APPS.find(([clave]) => t.includes(clave));
  if (!app) return "No conozco esa app. Tengo Val Q, Bitácora, BilleFlash, Mi Diario y Focus Flow.";
  ofrecerEnlace(new URL(app[1], RAIZ).href, `Abrir ${app[2]}`);
  return `Abriendo ${app[2]}.`;
}
async function buscarEnInternet(consulta) {
  for (const modelo of BUSCADORES) {
    const r = await puente("groq", { cuerpo: { model: modelo, max_tokens: 700, messages: [{ role: "user",
      content: `Busca en internet y responde en español, en 2 o 3 frases, con datos concretos, cifras y la fecha de la información, sin markdown: ${consulta}` }] } });
    if (r.codigo === 429) throw new Error("Groq está ocupado ahorita. Pídemelo otra vez en un minuto.");
    const texto = r.codigo === 200 && r.respuesta.choices && r.respuesta.choices[0].message.content;
    if (texto && texto.trim()) return sinMarkdown(texto);
  }
  return "No pude buscar eso ahorita. Inténtalo en un rato.";
}
async function tabla({ titulo, columnas = [], filas = [] }) {
  if (!columnas.length) return "¿Qué columnas le pongo a la tabla?";
  const r = await puente("hoja_nueva", { titulo: titulo || "Tabla de Rojo", columnas, filas });
  ofrecerEnlace(r.url, "Abrir la hoja");
  return `Listo, te armé la hoja «${titulo}» en tu Google Drive.`;
}

// ------------------------------------------------------------------ memoria (solo en este celular)
function recordar({ dato }) {
  const lista = almacen.leer("memoria", []);
  lista.push({ fecha: isoDia(new Date()), dato: String(dato || "").trim() });
  almacen.guardar("memoria", lista.slice(-50));
  return "Guardado.";
}
function olvidar({ dato }) {
  const palabras = limpiar(dato).split(" ").filter((p) => p.length > 2);
  const lista = almacen.leer("memoria", []);
  const quedan = lista.filter((m) => !palabras.length || !palabras.every((p) => limpiar(m.dato).includes(p)));
  almacen.guardar("memoria", quedan);
  return quedan.length < lista.length ? "Listo, lo olvidé." : "No tenía eso guardado.";
}

// ------------------------------------------------------------------ el cerebro: Groq por tu puente
const funcion = (name, description, properties = {}, required = []) => (
  { type: "function", function: { name, description, parameters: { type: "object", properties, required } } });
const TEXTO = { type: "string" };
const HERRAMIENTAS = [
  funcion("agenda", "Lee su Google Calendar.", { dia: { type: "string", description: "hoy, mañana, pasado mañana, esta semana o un día: el lunes, el martes…" } }, ["dia"]),
  funcion("crear_evento", "Agenda un evento en su Google Calendar (directo, sin que tenga que guardarlo).", {
    titulo: TEXTO, fecha: { type: "string", description: "AAAA-MM-DD" },
    hora: { type: "string", description: "HH:MM en 24 horas; vacío = todo el día" },
    duracion_min: { type: "integer" }, aviso_min: { type: "integer", description: "minutos antes para avisarle (opcional)" } }, ["titulo", "fecha"]),
  funcion("recordatorio", "Le avisa en el celular a una hora (lo pone en su Google Calendar con aviso).", {
    que: TEXTO, fecha: { type: "string", description: "AAAA-MM-DD; vacío = hoy" }, hora: { type: "string", description: "HH:MM en 24 horas" } }, ["que", "hora"]),
  funcion("mover_evento", "Prepara mover un evento a otra fecha u hora. Devuelve una pregunta de confirmación: léela tal cual.", {
    buscar: { type: "string", description: "palabras del título" }, dia: { type: "string", description: "AAAA-MM-DD en que está ahora (opcional)" },
    fecha: { type: "string", description: "nueva fecha AAAA-MM-DD (vacío = la misma)" }, hora: { type: "string", description: "nueva hora HH:MM (vacío = la misma)" } }, ["buscar"]),
  funcion("borrar_evento", "Prepara borrar un evento. Devuelve una pregunta de confirmación: léela tal cual.", {
    buscar: { type: "string", description: "palabras del título" }, dia: { type: "string", description: "AAAA-MM-DD del evento (opcional)" } }, ["buscar"]),
  funcion("confirmar_cambio_agenda", "Hace el cambio de agenda pendiente. SOLO si acaba de decir que sí a la pregunta."),
  funcion("correos", "Lee su Gmail (solo leer): los sin leer, o los que coincidan con una búsqueda de Gmail, con un trocito de cada uno.", { buscar: TEXTO }),
  funcion("whatsapp", "Deja listo un mensaje de WhatsApp para un contacto guardado o un número; la persona lo envía.", { para: TEXTO, mensaje: TEXTO }, ["para", "mensaje"]),
  funcion("guardar_contacto", "Guarda el número de WhatsApp de un contacto.", { nombre: TEXTO, numero: TEXTO }, ["nombre", "numero"]),
  funcion("poner_musica", "Abre YouTube Music con lo que pide.", { que: TEXTO }, ["que"]),
  funcion("abrir_app", "Abre una de sus apps: Val Q, Bitácora, BilleFlash, Mi Diario o Focus Flow.", { cual: TEXTO }, ["cual"]),
  funcion("clima", "El clima de una ciudad (ahora, y con detalle el pronóstico).", { lugar: TEXTO, detalle: { type: "boolean" } }, ["lugar"]),
  funcion("buscar_en_internet", "Busca en internet datos actuales: noticias, precios, resultados, horarios.", { consulta: TEXTO }, ["consulta"]),
  funcion("tabla", "Crea una hoja de cálculo de Google con columnas (y filas si corresponde) y la abre.", {
    titulo: TEXTO, columnas: { type: "array", items: TEXTO },
    filas: { type: "array", items: { type: "array", items: TEXTO } } }, ["titulo", "columnas"]),
  funcion("recordar", "Guarda un dato que te pidió recordar.", { dato: TEXTO }, ["dato"]),
  funcion("olvidar", "Olvida un dato que tenías guardado.", { dato: TEXTO }, ["dato"]),
  funcion("en_la_laptop", "Le pide algo a Rojo en la laptop (poner o pausar música, abrir programas, páginas o archivos, " +
    "Word, Excel, sus apuntes, apagar la laptop…) y devuelve lo que contestó. Úsalo cuando diga «en la laptop…».",
    { orden: { type: "string", description: "lo que hay que hacer, en palabras de la persona" } }, ["orden"]),
  funcion("laptop_prendida", "Dice si Rojo está prendido en la laptop."),
];
const HACER = {
  agenda: ({ dia }) => leerAgenda(limpiar(dia || "hoy")),
  crear_evento: (a) => crearEvento(a),
  recordatorio: (a) => recordatorio(a),
  mover_evento: (a) => prepararCambio("mover", a),
  borrar_evento: (a) => prepararCambio("borrar", a),
  confirmar_cambio_agenda: () => confirmarCambio(),
  correos: ({ buscar = "" }) => correos(buscar, true),
  whatsapp: ({ para, mensaje }) => whatsapp(para, mensaje),
  guardar_contacto: ({ nombre, numero }) => guardarContacto(nombre, numero),
  poner_musica: ({ que }) => musica(que),
  abrir_app: ({ cual }) => abrirApp(cual),
  clima: ({ lugar, detalle = false }) => clima(lugar || ciudad(), detalle),
  buscar_en_internet: ({ consulta }) => buscarEnInternet(consulta),
  tabla: (a) => tabla(a),
  recordar: (a) => recordar(a),
  olvidar: (a) => olvidar(a),
  en_la_laptop: ({ orden }) => enLaLaptop(orden),
  laptop_prendida: () => laptopPrendida(),
};

function sistema() {
  const ahora = new Date();
  const n = almacen.leer("nombre", "") || "el usuario";
  const recuerdos = almacen.leer("memoria", []).map((m) => `- (${m.fecha}) ${m.dato}`).join("\n") || "(nada todavía)";
  return { role: "system", content:
    `Eres ${asistente()}, el asistente personal de ${n}, que es peruano y vive en ${ciudad()}. Estás en su celular ` +
    "(Rojo de bolsillo); en su laptop vive la otra parte de ti.\n" +
    "Hablas en español de forma breve (de 1 a 3 frases), clara y con un toque de humor elegante. Tus respuestas se " +
    "leen en voz alta: no uses listas, emojis, asteriscos ni markdown.\n" +
    `Ahora es ${DIAS[ahora.getDay()]} ${ahora.getDate()} de ${MESES[ahora.getMonth()]} de ${ahora.getFullYear()}, ` +
    `${dosDigitos(ahora.getHours())}:${dosDigitos(ahora.getMinutes())}.\n` +
    "Usa las herramientas cuando sirvan; no inventes datos. Para mover o borrar eventos usa mover_evento o " +
    "borrar_evento: te devuelven una pregunta; léela tal cual y espera a que diga que sí. Para recordatorios usa " +
    "recordatorio. WhatsApp: solo dejas el mensaje listo y la persona lo envía. Busca en internet antes de responder " +
    "sobre noticias, precios o datos actuales.\n" +
    "Desde el celular no puedes leer sus mensajes de WhatsApp. Lo que es de la laptop (sus apuntes en PDF, Word, Excel, " +
    "la música de la laptop, apagarla) se lo pides a Rojo en la laptop con en_la_laptop.\n\n" +
    `Lo que recuerdas:\n${recuerdos}` };
}

async function pedirGroq(mensajes, herramientas = null) {
  const preferido = almacen.leer("modelo", MODELOS[0]);
  const orden = [preferido, ...MODELOS.filter((m) => m !== preferido)];
  for (const modelo of orden) {
    const cuerpo = { model: modelo, messages: mensajes, max_tokens: 1024 };
    if (herramientas) cuerpo.tools = herramientas;
    if (modelo.startsWith("openai/gpt-oss")) cuerpo.reasoning_effort = "low";
    let r = await puente("groq", { cuerpo });
    if (r.codigo === 400 && cuerpo.reasoning_effort && /reasoning/i.test(JSON.stringify(r.respuesta))) {
      delete cuerpo.reasoning_effort;
      r = await puente("groq", { cuerpo });
    }
    if (r.codigo === 200 && r.respuesta.choices) {
      if (modelo !== preferido) almacen.guardar("modelo", modelo);
      return r.respuesta.choices[0].message;
    }
    if (r.codigo === 429) throw new Error("Groq está ocupado ahorita (es el límite gratis por minuto). Pídemelo otra vez en un momento.");
    if (r.codigo === 401) throw new Error("Groq no aceptó la clave guardada en tu puente. En la laptop, vuelve a conectar el puente con la opción 15.");
  }
  throw new Error("Ningún modelo de Groq respondió. Inténtalo en un rato.");
}

async function cerebro(texto) {
  historial.push({ role: "user", content: texto });
  while (historial.length > 24 || (historial.length && historial[0].role !== "user")) historial.shift();
  for (let vuelta = 0; vuelta < 6; vuelta++) {
    const msg = await pedirGroq([sistema(), ...historial], HERRAMIENTAS);
    const llamadas = msg.tool_calls || [];
    const guardado = { role: "assistant", content: msg.content || "" };
    if (llamadas.length) guardado.tool_calls = llamadas;
    historial.push(guardado);
    if (!llamadas.length) return sinMarkdown(msg.content) || "Listo.";
    for (const ll of llamadas) {
      let salida;
      try {
        const hacer = HACER[ll.function.name];
        salida = hacer ? String(await hacer(JSON.parse(ll.function.arguments || "{}"))) : "No tengo esa herramienta.";
      } catch (e) {
        salida = e instanceof SinPuente ? "El celular no está conectado con el puente de Google." : `Error: ${e.message || e}`;
      }
      historial.push({ role: "tool", tool_call_id: ll.id, content: salida });
    }
  }
  return "Me enredé con eso. ¿Me lo dices de otra forma?";
}

// ------------------------------------------------------------------ conexión con la laptop (código QR)
function conectarCon(enlace) {
  const m = /#c=([\w-]+)/.exec(enlace || "");
  if (!m) return false;
  try {
    let b64 = m[1].replace(/-/g, "+").replace(/_/g, "/");
    while (b64.length % 4) b64 += "=";
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const d = JSON.parse(new TextDecoder().decode(bytes));
    if (!/^https:\/\/script\.google\.com\/.+\/exec$/.test(d.u) || !d.k || String(d.k).length < 24) return false;
    almacen.guardar("conexion", { u: d.u, k: d.k });
    if (d.n) almacen.guardar("nombre", d.n);
    if (d.ci) almacen.guardar("ciudad", d.ci);
    if (d.a) almacen.guardar("asistente", d.a);
    contactosGuardados = null;
    return true;
  } catch {
    return false;
  }
}

// ------------------------------------------------------------------ la tarjeta de hoy
async function actualizarHoy() {
  const conectado = Boolean(conexion());
  $("conectar").classList.toggle("oculto", conectado);
  $("hoy").classList.toggle("oculto", !conectado);
  $("conexion").textContent = conectado ? `${asistente()} · conectado` : `${asistente()} de bolsillo`;
  if (!conectado) return;
  const ahora = new Date();
  const noche = ahora.getHours() >= 19;                   // en la noche, también lo de mañana
  $("hoy-titulo").textContent = `Hoy, ${DIAS[ahora.getDay()]} ${ahora.getDate()}`;
  const lista = $("hoy-lista");
  const fila = (ev) => {
    const li = document.createElement("li");
    const h = document.createElement("span");
    h.className = "h";
    const i = new Date(ev.inicio);
    h.textContent = ev.todo_el_dia ? "Todo el día" : `${dosDigitos(i.getHours())}:${dosDigitos(i.getMinutes())}`;
    const titulo = document.createElement("span");
    titulo.textContent = ev.titulo;
    li.append(h, titulo);
    return li;
  };
  const nota = (texto, clase = "vacio") => Object.assign(document.createElement("li"), { className: clase, textContent: texto });
  try {
    const evs = await eventos(hoyLocal(), noche ? 2 : 1);
    const manana = sumarDias(hoyLocal(), 1);
    const deHoy = evs.filter((ev) => fechaDe(ev) < manana);
    const filas = deHoy.length ? deHoy.map(fila) : [nota("Nada en tu agenda. Día libre.")];
    if (noche) {
      const deManana = evs.filter((ev) => fechaDe(ev) >= manana);
      filas.push(nota(`Mañana, ${DIAS[manana.getDay()]} ${manana.getDate()}`, "subtitulo"),
        ...(deManana.length ? deManana.map(fila) : [nota("Nada todavía.")]));
    }
    lista.replaceChildren(...filas);
  } catch (e) {
    lista.replaceChildren(nota(e.message));
  }
  revisarPuente();
}

/** Una vez al día: si el puente de tu cuenta es más viejo que esta app, te avisa cómo actualizarlo. */
async function revisarPuente() {
  const hoy = isoDia(new Date());
  const info = almacen.leer("puente-info", null);
  if (info && Date.now() - (info.cuando || 0) < 300000) return;
  try {
    const hola = await puente("hola");
    const v = Number(hola.version) || 0;
    almacen.guardar("puente-info", { voz: Boolean(hola.voz), voz_eleven: hola.voz_eleven || "", version: v, cuando: Date.now() });
    llenarVoces();
    if (almacen.leer("puente-revisado", "") === hoy) return;          // el aviso de versión, una vez al día
    almacen.guardar("puente-revisado", hoy);
    if (v < PUENTE_ESPERADO) {
      aviso(`Tu puente de Google es viejo (versión ${v}). En la laptop: jarvis.bat, opción 15, y luego aquí todo sigue igual.`, 12000);
    }
  } catch { /* sin internet: mañana se revisa */ }
}

/** El enlace del código QR (…/rojo-movil/#c=…): conecta y borra la clave de la dirección. */
function revisarEnlace() {
  if (!location.hash.startsWith("#c=")) return;
  const ok = conectarCon(location.hash);
  history.replaceState(null, "", location.pathname + location.search);
  if (ok) {
    mostrarRojo(`¡Listo${nombreCorto() ? ", " + nombreCorto() : ""}! Ya estoy conectado con tu cuenta de Google. ` +
      "Para tenerme a un toque: menú ⋮ de Chrome → Agregar a la pantalla principal.");
    $("nombre-rojo").textContent = asistente();
  } else {
    aviso("Ese código no funcionó. Pide uno nuevo en la laptop: «Rojo, conecta mi celular».", 10000);
  }
}

// ------------------------------------------------------------------ arranque
function llenarVoces() {
  const select = $("voz");
  const lista = voces();
  const guardada = vozGuardada();
  const elegida = guardada.startsWith("eleven:") ? null : vozElegida();
  const opcion = (value, textContent, selected) => Object.assign(document.createElement("option"), { value, textContent, selected });
  const eleven = conexion() || guardada.startsWith("eleven:")
    ? VOCES_ELEVEN.map(([id, nombre]) => opcion(`eleven:${id}`, `${nombre} · ElevenLabs (la de la laptop)`, guardada === `eleven:${id}`))
    : [];
  const delCelular = lista.length ? lista.map((v) => opcion(v.name, `${v.name} (${v.lang})`, Boolean(elegida && v.name === elegida.name)))
    : [opcion("", "La del celular", !guardada.startsWith("eleven:"))];
  select.replaceChildren(...eleven, ...delCelular);
}

function iniciar() {
  $("version").textContent = VERSION;
  $("nombre-rojo").textContent = asistente();
  revisarEnlace();
  window.addEventListener("hashchange", () => {        // el código QR abierto con la app ya abierta
    revisarEnlace();
    actualizarHoy();
  });
  const reloj = () => {
    const d = new Date();
    $("reloj").textContent = `${dosDigitos(d.getHours())}:${dosDigitos(d.getMinutes())}`;
  };
  reloj();
  setInterval(reloj, 15000);

  $("nucleo").addEventListener("click", () => {
    if (estadoActual === "hablando") {
      callar();
      estado("esperando");
      return;
    }
    if (reconociendo) {
      reconociendo.stop();
      return;
    }
    if (!ocupado) conversar();
  });
  $("form").addEventListener("submit", (e) => {
    e.preventDefault();
    const texto = $("pregunta").value.trim();
    if (!texto || ocupado) return;
    $("pregunta").value = "";
    $("pregunta").blur();
    ocupado = true;
    turno(texto).finally(() => { ocupado = false; });
  });
  for (const boton of $("atajos").querySelectorAll("button")) {
    boton.addEventListener("click", () => {
      if (ocupado) return;
      ocupado = true;
      turno(boton.textContent).finally(() => { ocupado = false; });
    });
  }
  $("hoy-recargar").addEventListener("click", actualizarHoy);

  const vozAlta = $("hablar-en-voz-alta");
  vozAlta.checked = almacen.leer("voz-alta", true);
  vozAlta.addEventListener("change", () => almacen.guardar("voz-alta", vozAlta.checked));
  const seguir = $("seguir");
  seguir.checked = almacen.leer("seguir", true);
  seguir.addEventListener("change", () => almacen.guardar("seguir", seguir.checked));
  const velocidad = $("velocidad");
  velocidad.value = String(almacen.leer("velocidad", 1.05));
  velocidad.addEventListener("change", () => {
    almacen.guardar("velocidad", Number(velocidad.value));
    hablar("Así de rápido hablo ahora.");
  });
  $("voz").addEventListener("change", (e) => {
    almacen.guardar("voz", e.target.value);
    hablar("Así sueno ahora.");
  });
  if ("speechSynthesis" in window) {
    llenarVoces();
    speechSynthesis.addEventListener("voiceschanged", llenarVoces);
  }
  $("form-enlace").addEventListener("submit", (e) => {
    e.preventDefault();
    if (conectarCon($("enlace").value.trim())) {
      $("enlace").value = "";
      aviso("¡Listo! Conectado con tu cuenta de Google.");
      actualizarHoy();
    } else {
      aviso("Ese enlace no funcionó. Pide uno nuevo en la laptop.");
    }
  });
  $("desconectar").addEventListener("click", () => {
    if (!conexion()) return;
    if (!confirm("¿Desconectar este celular de tu cuenta de Google? Para volver, escanea otra vez el código de la laptop.")) return;
    almacen.borrar("conexion");
    contactosGuardados = null;
    actualizarHoy();
    aviso("Listo, este celular ya no está conectado.");
  });

  let instalar = null;
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    instalar = e;
    $("instalar").classList.remove("oculto");
  });
  $("instalar").addEventListener("click", async () => {
    if (!instalar) return;
    instalar.prompt();
    await instalar.userChoice.catch(() => null);
    instalar = null;
    $("instalar").classList.add("oculto");
  });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") actualizarHoy();
  });
  actualizarHoy();

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => null);
  if (new URLSearchParams(location.search).get("hablar") === "1") conversar();
}

iniciar();
