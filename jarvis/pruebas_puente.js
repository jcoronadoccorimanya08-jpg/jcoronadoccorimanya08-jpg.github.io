// Pruebas del puente de Google (puente.gs) con Google simulado. Se corre con: node pruebas_puente.js
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const props = {};
const cache = {};
let eventos = [];
let siguienteId = 1;
const hecho = [];

function evento(titulo, inicio, fin, todoElDia = false) {
  const ev = {
    id: 'ev' + siguienteId++, titulo, inicio: new Date(inicio), fin: new Date(fin), todoElDia, descripcion: '',
    getId() { return this.id; }, getTitle() { return this.titulo; }, getStartTime() { return this.inicio; },
    getEndTime() { return this.fin; }, isAllDayEvent() { return this.todoElDia; }, getLocation() { return ''; },
    getAllDayStartDate() { return this.inicio; },
    getDescription() { return this.descripcion; }, setDescription(d) { this.descripcion = d; },
    setTime(i, f) { this.inicio = i; this.fin = f; }, setAllDayDate(d) { this.inicio = d; },
    removeAllReminders() { this.avisos = []; }, addPopupReminder(m) { this.avisos.push(m); },
    deleteEvent() { eventos = eventos.filter((e) => e !== this); hecho.push('borrado ' + this.titulo); },
  };
  eventos.push(ev);
  return ev;
}

const contexto = {
  PropertiesService: { getScriptProperties: () => ({ getProperty: (k) => (k in props ? props[k] : null), setProperty: (k, v) => { props[k] = v; } }) },
  ContentService: { MimeType: { JSON: 'json' }, createTextOutput: (t) => ({ texto: t, setMimeType() { return this; } }) },
  Session: { getScriptTimeZone: () => 'America/La_Paz' },
  CalendarApp: { getDefaultCalendar: () => ({
    getEvents: (d, h) => eventos.filter((e) => e.inicio < h && e.fin > d).sort((a, b) => a.inicio - b.inicio),
    getEventById: (id) => eventos.find((e) => e.id === id) || null,
    createEvent: (t, i, f) => evento(t, i, f),
    createAllDayEvent: (t, d) => evento(t, d, new Date(d.getTime() + 864e5), true),
  }) },
  GmailApp: { search: (q, desde, max) => [{
    getMessages: () => [{ getFrom: () => 'UNITEPC <avisos@u.edu>', getDate: () => new Date('2026-11-30T12:00:00Z'), getPlainBody: () => 'Mañana   no hay clases.' }],
    getFirstMessageSubject: () => 'Suspensión de clases', isUnread: () => true }].slice(0, max) },
  SpreadsheetApp: {
    create: (titulo) => { const filas = []; return { getActiveSheet: () => ({ appendRow: (f) => filas.push(f), getRange: () => ({ setFontWeight() {} }), setFrozenRows() {} }), getUrl: () => 'https://docs.google.com/x', getId: () => 'hoja1', filas }; },
    openById: () => ({ getActiveSheet: () => ({ appendRow: (f) => hecho.push('fila ' + f.join(',')), getLastRow: () => 2 }) }),
  },
  UrlFetchApp: { fetch: (url, op) => {
    if (url.includes('elevenlabs')) { hecho.push('voz ' + op.headers['xi-api-key'] + ' ' + url.split('/')[5].split('?')[0]); return { getResponseCode: () => 200, getContent: () => [1, 2, 3] }; }
    hecho.push('groq ' + op.headers.Authorization); return { getResponseCode: () => 200, getContentText: () => JSON.stringify({ choices: [{ message: { content: 'hola' } }] }) }; } },
  Utilities: { formatDate: (d) => new Date(d.getTime() - 4 * 36e5).toISOString().slice(0, 10), base64Encode: (b) => Buffer.from(b).toString('base64') },
  CacheService: { getScriptCache: () => ({ get: (k) => (k in cache ? cache[k] : null), put: (k, v) => { cache[k] = v; } }) },
  LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
};
vm.createContext(contexto);
vm.runInContext(fs.readFileSync(__dirname + '/puente.gs', 'utf8'), contexto);
const pedir = (cuerpo) => JSON.parse(contexto.doPost({ postData: { contents: JSON.stringify(cuerpo) } }).texto);

const CLAVE = 'x'.repeat(32);
assert.deepStrictEqual(pedir({ accion: 'hola', clave: 'nada' }), { ok: false, error: 'Clave incorrecta.' });
assert.strictEqual(pedir({ accion: 'configurar', clave_nueva: 'corta' }).ok, false);
assert.strictEqual(pedir({ accion: 'configurar', clave_nueva: CLAVE, groq: 'gsk_1' }).ok, true);
assert.strictEqual(pedir({ accion: 'voz', clave: CLAVE, texto: 'hola' }).error, 'El puente no tiene tu clave de ElevenLabs.');
assert.ok(pedir({ accion: 'configurar', clave: CLAVE, clave_nueva: CLAVE, groq: 'gsk_1', eleven: 'sk_e', voz_eleven: 'chris' }).ok);
const hola = pedir({ accion: 'hola', clave: CLAVE });
assert.ok(hola.voz && hola.voz_eleven === 'chris' && hola.version === 3);
assert.strictEqual(pedir({ accion: 'voz', clave: CLAVE, texto: 'hola' }).audio, Buffer.from([1, 2, 3]).toString('base64'));
assert.ok(hecho.includes('voz sk_e chris'));
// Órdenes del celular a la laptop
assert.strictEqual(pedir({ accion: 'laptop', clave: CLAVE }).laptop, null);
const orden = pedir({ accion: 'orden_dejar', clave: CLAVE, texto: 'pon música de Soda Stereo' });
const tomadas = pedir({ accion: 'orden_tomar', clave: CLAVE, estado: { version: 37 } }).ordenes;
assert.deepStrictEqual(tomadas, [{ id: orden.id, texto: 'pon música de Soda Stereo' }]);
assert.deepStrictEqual(pedir({ accion: 'orden_tomar', clave: CLAVE }).ordenes, []);          // no se repite
assert.strictEqual(pedir({ accion: 'orden_ver', clave: CLAVE, id: orden.id }).respuesta, null);
assert.ok(pedir({ accion: 'orden_responder', clave: CLAVE, id: orden.id, respuesta: 'Poniendo Soda Stereo.' }).ok);
const visto = pedir({ accion: 'orden_ver', clave: CLAVE, id: orden.id });
assert.ok(visto.respuesta === 'Poniendo Soda Stereo.' && visto.tomada && visto.laptop.vista > 0);
assert.strictEqual(pedir({ accion: 'configurar', clave_nueva: 'y'.repeat(32) }).error, 'El puente ya tiene dueño.');
assert.strictEqual(pedir({ accion: 'hola', clave: CLAVE }).zona, 'America/La_Paz');

const manana = new Date(Date.now() + 864e5);
const creado = pedir({ accion: 'crear_evento', clave: CLAVE, titulo: 'Práctico FINAL – Hematología', inicio: manana.toISOString() });
assert.ok(creado.ok && creado.evento.titulo === 'Práctico FINAL – Hematología');
assert.strictEqual(new Date(creado.evento.fin) - new Date(creado.evento.inicio), 36e5);
assert.strictEqual(pedir({ accion: 'agenda', clave: CLAVE, desde: new Date().toISOString(), dias: 3 }).eventos.length, 1);
const nuevo = new Date(manana.getTime() + 2 * 864e5);
const movido = pedir({ accion: 'mover_evento', clave: CLAVE, buscar: 'practico hematologia', inicio: nuevo.toISOString() });
assert.ok(movido.ok, JSON.stringify(movido));
assert.strictEqual(new Date(movido.evento.inicio).getTime(), nuevo.getTime());
assert.strictEqual(new Date(movido.evento.fin) - new Date(movido.evento.inicio), 36e5);        // misma duración
assert.strictEqual(pedir({ accion: 'borrar_evento', clave: CLAVE, buscar: 'cardiologia' }).error, 'No encontré ese evento.');
assert.ok(pedir({ accion: 'borrar_evento', clave: CLAVE, buscar: 'HEMATOLOGÍA' }).ok);
assert.deepStrictEqual(eventos, []);

// Una clase que se repite cada semana: todas las veces tienen el mismo id; se borra solo la de ese día.
const lunes = new Date(Date.now() + 2 * 864e5);
const semana = [0, 7, 14].map((d) => evento('Clase de Anatomía', new Date(lunes.getTime() + d * 864e5), new Date(lunes.getTime() + d * 864e5 + 72e5)));
semana.forEach((ev) => { ev.id = 'serie1'; });
evento('Anatomía práctica', new Date(lunes.getTime() + 36e5), new Date(lunes.getTime() + 72e5));
const varios = pedir({ accion: 'buscar_evento', clave: CLAVE, buscar: 'clase anatomia' });
assert.deepStrictEqual(varios.eventos.map((e) => e.titulo), ['Clase de Anatomía', 'Clase de Anatomía', 'Clase de Anatomía']);
const parcial = pedir({ accion: 'buscar_evento', clave: CLAVE, buscar: 'anatomia fisiologia' });
assert.strictEqual(parcial.eventos.length, 4);                        // nadie tiene las dos palabras: los que tienen una
const segunda = varios.eventos[1];
assert.ok(pedir({ accion: 'borrar_evento', clave: CLAVE, id: segunda.id, en: segunda.inicio }).ok);
assert.deepStrictEqual(eventos.map((e) => e.inicio.getTime()).sort(),
  [lunes.getTime(), lunes.getTime() + 36e5, lunes.getTime() + 14 * 864e5].sort());
assert.strictEqual(pedir({ accion: 'borrar_evento', clave: CLAVE, id: segunda.id, en: segunda.inicio }).error,
  'Ese evento ya cambió o ya no está.');
const todoElDia = pedir({ accion: 'crear_evento', clave: CLAVE, titulo: 'Feria', inicio: '2026-12-05T12:00:00-04:00', todo_el_dia: true });
assert.strictEqual(todoElDia.evento.fecha, '2026-12-05');
const recordatorio = pedir({ accion: 'crear_evento', clave: CLAVE, titulo: '⏰ Sacar la ropa', inicio: manana.toISOString(), aviso: 0 });
assert.deepStrictEqual(eventos.find((e) => e.id === recordatorio.evento.id).avisos, [0]);
assert.strictEqual(pedir({ accion: 'hola', clave: CLAVE }).version, 3);

const correos = pedir({ accion: 'correos', clave: CLAVE }).correos;
assert.deepStrictEqual([correos[0].asunto, correos[0].resumen], ['Suspensión de clases', 'Mañana no hay clases.']);
assert.strictEqual(pedir({ accion: 'hoja_nueva', clave: CLAVE, titulo: 'Notas', columnas: ['Materia', 'Nota'] }).id, 'hoja1');
assert.ok(pedir({ accion: 'hoja_agregar', clave: CLAVE, id: 'hoja1', fila: ['Hemato', 80] }).ok);
const g = pedir({ accion: 'groq', clave: CLAVE, cuerpo: { model: 'x', messages: [] } });
assert.strictEqual(g.respuesta.choices[0].message.content, 'hola');
assert.ok(hecho.includes('groq Bearer gsk_1'));
assert.deepStrictEqual(pedir({ accion: 'contactos', clave: CLAVE, guardar: { mama: { numero: '+591' } } }).contactos, { mama: { numero: '+591' } });
assert.strictEqual(pedir({ accion: 'otra', clave: CLAVE }).error, 'No conozco «otra».');
console.log('puente: todas las pruebas pasaron');
