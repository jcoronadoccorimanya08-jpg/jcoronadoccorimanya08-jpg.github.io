/**
 * Puente de Rojo — se pega en TU cuenta de Google (script.google.com) y se publica como «Aplicación web».
 *
 * Le permite a Rojo (en la laptop y en el celular) usar TU agenda, TU Gmail (solo leer) y hojas de cálculo,
 * y a «Rojo de bolsillo» (celular) hablar con Groq. Nada es público: solo responde a quien tenga la clave
 * secreta que Rojo genera y guarda en tu laptop y en tu celular. La clave secreta y tu clave de Groq quedan
 * en las «propiedades del script» (en tu cuenta), nunca en este código.
 *
 * Este código no tiene ningún dato tuyo: es el mismo para cualquiera.
 */
var VERSION_PUENTE = 2;

function doGet() {
  return salida_({ ok: true, puente: 'Rojo', version: VERSION_PUENTE });
}

function doPost(e) {
  var pedido = {};
  try {
    pedido = JSON.parse((e && e.postData && e.postData.contents) || '{}');
  } catch (err) {
    return salida_({ ok: false, error: 'No entendí el pedido.' });
  }
  var props = PropertiesService.getScriptProperties();
  var clave = props.getProperty('CLAVE');

  // La primera vez, Rojo (en tu laptop) elige la clave secreta y guarda tu clave de Groq.
  if (pedido.accion === 'configurar') {
    if (clave && pedido.clave !== clave) return salida_({ ok: false, error: 'El puente ya tiene dueño.' });
    if (!pedido.clave_nueva || String(pedido.clave_nueva).length < 24) return salida_({ ok: false, error: 'Clave muy corta.' });
    props.setProperty('CLAVE', String(pedido.clave_nueva));
    if (pedido.groq) props.setProperty('GROQ', String(pedido.groq));
    return salida_({ ok: true });
  }
  if (!clave || pedido.clave !== clave) return salida_({ ok: false, error: 'Clave incorrecta.' });

  var acciones = {
    hola: function () { return { version: VERSION_PUENTE, zona: Session.getScriptTimeZone() }; },
    agenda: agenda_,
    crear_evento: crearEvento_,
    buscar_evento: buscarEvento_,
    mover_evento: moverEvento_,
    borrar_evento: borrarEvento_,
    correos: correos_,
    hoja_nueva: hojaNueva_,
    hoja_agregar: hojaAgregar_,
    groq: groq_,
    contactos: contactos_
  };
  var hacer = acciones[pedido.accion];
  if (!hacer) return salida_({ ok: false, error: 'No conozco «' + pedido.accion + '».' });
  try {
    var resultado = hacer(pedido) || {};
    resultado.ok = true;
    return salida_(resultado);
  } catch (err) {
    return salida_({ ok: false, error: String(err && err.message || err).slice(0, 300) });
  }
}

function salida_(objeto) {
  return ContentService.createTextOutput(JSON.stringify(objeto)).setMimeType(ContentService.MimeType.JSON);
}

// ------------------------------------------------------------------ agenda
function evento_(ev) {
  var datos = {
    id: ev.getId(),
    titulo: ev.getTitle(),
    inicio: ev.getStartTime().toISOString(),
    fin: ev.getEndTime().toISOString(),
    todo_el_dia: ev.isAllDayEvent(),
    lugar: ev.getLocation() || '',
    descripcion: String(ev.getDescription() || '').slice(0, 300)
  };
  // De todo el día: la fecha tal cual, para que la zona horaria no la cambie.
  if (datos.todo_el_dia) datos.fecha = Utilities.formatDate(ev.getAllDayStartDate(), Session.getScriptTimeZone(), 'yyyy-MM-dd');
  return datos;
}

function agenda_(p) {
  var desde = p.desde ? new Date(p.desde) : new Date();
  var hasta = p.hasta ? new Date(p.hasta) : new Date(desde.getTime() + (p.dias || 1) * 864e5);
  var eventos = CalendarApp.getDefaultCalendar().getEvents(desde, hasta);
  return { eventos: eventos.map(evento_) };
}

function crearEvento_(p) {
  if (!p.titulo || !p.inicio) throw new Error('Falta el título o la fecha.');
  var cal = CalendarApp.getDefaultCalendar();
  var inicio = new Date(p.inicio);
  var ev = p.todo_el_dia
    ? cal.createAllDayEvent(p.titulo, inicio)
    : cal.createEvent(p.titulo, inicio, p.fin ? new Date(p.fin) : new Date(inicio.getTime() + 36e5));
  if (p.descripcion) ev.setDescription(p.descripcion);
  if (p.aviso !== undefined && p.aviso !== null && p.aviso !== '') {   // para recordatorios: te avisa el celular
    ev.removeAllReminders();
    ev.addPopupReminder(Math.max(0, Number(p.aviso) || 0));
  }
  return { evento: evento_(ev) };
}

function normal_(texto) {
  return String(texto || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim();
}

/** Los eventos cuyo título tiene más palabras de las que dijiste (desde hace una hora hasta 4 meses). */
function coincidencias_(p) {
  var palabras = normal_(p.buscar).split(' ').filter(function (x) { return x.length > 2; });
  if (!palabras.length) throw new Error('¿Qué evento?');
  var ahora = new Date();
  var desde = p.desde ? new Date(p.desde) : new Date(ahora.getTime() - 36e5);
  var hasta = p.hasta ? new Date(p.hasta) : new Date(ahora.getTime() + 120 * 864e5);
  var mejor = 0;
  var lista = [];
  CalendarApp.getDefaultCalendar().getEvents(desde, hasta).forEach(function (ev) {
    var titulo = normal_(ev.getTitle());
    var n = palabras.filter(function (x) { return titulo.indexOf(x) >= 0; }).length;
    if (!n || n < mejor) return;
    if (n > mejor) { mejor = n; lista = []; }
    lista.push(ev);
  });
  if (!lista.length) throw new Error('No encontré ese evento.');
  return lista;
}

/** El evento exacto: por id y por su hora de inicio (en uno que se repite cada semana, solo ese día). */
function encontrar_(p) {
  if (p.id) {
    var cal = CalendarApp.getDefaultCalendar();
    if (p.en) {
      var en = new Date(p.en);
      var mismo = cal.getEvents(new Date(en.getTime() - 6e4), new Date(en.getTime() + 6e4)).filter(function (ev) {
        return ev.getId() === p.id && ev.getStartTime().getTime() === en.getTime();
      });
      if (!mismo.length) throw new Error('Ese evento ya cambió o ya no está.');
      return mismo[0];
    }
    var porId = cal.getEventById(p.id);
    if (porId) return porId;
  }
  return coincidencias_(p)[0];
}

function buscarEvento_(p) {
  var lista = coincidencias_(p);
  return { evento: evento_(lista[0]), eventos: lista.slice(0, 5).map(evento_) };
}

function moverEvento_(p) {
  var ev = encontrar_(p);
  if (!p.inicio) throw new Error('¿A qué fecha y hora lo muevo?');
  var inicio = new Date(p.inicio);
  var duracion = ev.getEndTime().getTime() - ev.getStartTime().getTime();
  var fin = p.fin ? new Date(p.fin) : new Date(inicio.getTime() + duracion);
  if (ev.isAllDayEvent()) ev.setAllDayDate(inicio);
  else ev.setTime(inicio, fin);
  return { evento: evento_(ev) };
}

function borrarEvento_(p) {
  var ev = encontrar_(p);
  var datos = evento_(ev);
  ev.deleteEvent();
  return { evento: datos };
}

// ------------------------------------------------------------------ Gmail (solo leer)
function correos_(p) {
  var consulta = p.buscar || 'is:unread in:inbox';
  var hilos = GmailApp.search(consulta, 0, Math.min(p.max || 5, 10));
  return {
    correos: hilos.map(function (hilo) {
      var mensajes = hilo.getMessages();
      var m = mensajes[mensajes.length - 1];
      return {
        de: m.getFrom(),
        asunto: hilo.getFirstMessageSubject(),
        fecha: m.getDate().toISOString(),
        resumen: String(m.getPlainBody() || '').replace(/\s+/g, ' ').slice(0, 500),
        no_leido: hilo.isUnread()
      };
    })
  };
}

// ------------------------------------------------------------------ hojas de cálculo
function hojaNueva_(p) {
  var libro = SpreadsheetApp.create(p.titulo || 'Tabla de Rojo');
  var hoja = libro.getActiveSheet();
  if (p.columnas && p.columnas.length) {
    hoja.appendRow(p.columnas);
    hoja.getRange(1, 1, 1, p.columnas.length).setFontWeight('bold');
    hoja.setFrozenRows(1);
  }
  (p.filas || []).forEach(function (fila) { hoja.appendRow(fila); });
  return { url: libro.getUrl(), id: libro.getId() };
}

function hojaAgregar_(p) {
  var hoja = SpreadsheetApp.openById(p.id).getActiveSheet();
  hoja.appendRow(p.fila || []);
  return { filas: hoja.getLastRow() };
}

// ------------------------------------------------------------------ Groq (para Rojo de bolsillo)
function groq_(p) {
  var llave = PropertiesService.getScriptProperties().getProperty('GROQ');
  if (!llave) throw new Error('El puente no tiene tu clave de Groq.');
  var r = UrlFetchApp.fetch('https://api.groq.com/openai/v1/chat/completions', {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + llave },
    payload: JSON.stringify(p.cuerpo || {}),
    muteHttpExceptions: true
  });
  var texto = r.getContentText() || '{}';
  var respuesta;
  try {
    respuesta = JSON.parse(texto);
  } catch (err) {
    respuesta = { error: texto.slice(0, 300) };
  }
  return { codigo: r.getResponseCode(), respuesta: respuesta };
}

// ------------------------------------------------------------------ contactos (laptop <-> celular)
function contactos_(p) {
  var props = PropertiesService.getScriptProperties();
  if (p.guardar) props.setProperty('CONTACTOS', JSON.stringify(p.guardar));
  return { contactos: JSON.parse(props.getProperty('CONTACTOS') || '{}') };
}
