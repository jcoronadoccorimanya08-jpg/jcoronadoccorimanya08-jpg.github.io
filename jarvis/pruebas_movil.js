// Pruebas de «Rojo de bolsillo» (la app del celular) en un celular simulado, con Google, Groq y el clima simulados.
// Se corre desde la carpeta del sitio con:  node jarvis/pruebas_movil.js   (necesita Playwright)
const http = require('http');
const fs = require('fs');
const path = require('path');
const assert = require('assert');
const { chromium, devices } = require('playwright');

const RAIZ = path.resolve(__dirname, '..');
const TIPOS = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.png': 'image/png',
  '.webmanifest': 'application/manifest+json' };
const PUENTE = 'https://script.google.com/macros/s/PRUEBA/exec';
const CLAVE = 'k'.repeat(43);

function servidor() {
  return new Promise((listo) => {
    const srv = http.createServer((req, res) => {
      let ruta = decodeURIComponent(new URL(req.url, 'http://x').pathname);
      if (ruta.endsWith('/')) ruta += 'index.html';
      const archivo = path.join(RAIZ, ruta);
      if (!archivo.startsWith(RAIZ) || !fs.existsSync(archivo)) { res.writeHead(404); res.end(); return; }
      res.writeHead(200, { 'Content-Type': TIPOS[path.extname(archivo)] || 'application/octet-stream' });
      res.end(fs.readFileSync(archivo));
    });
    srv.listen(0, '127.0.0.1', () => listo(srv));
  });
}

const hoyLaPaz = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/La_Paz' }).format(new Date());
const sinTildes = (t) => t.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');

// Lo que hace puente.gs (y Groq detrás), simulado.
function puenteFalso() {
  const estado = { eventos: [], hecho: [], contactos: { mama: { nombre: 'Mamá', numero: '+59171234567' } }, siguiente: 1,
    version: 3, fallarUnaVez: false, laptop: null, ordenes: [], voces: [] };
  const agregar = (titulo, inicio, fin) => {
    const ev = { id: `ev${estado.siguiente++}`, titulo, inicio: new Date(inicio).toISOString(),
      fin: new Date(fin || new Date(inicio).getTime() + 36e5).toISOString(), todo_el_dia: false };
    estado.eventos.push(ev);
    return ev;
  };
  agregar('Práctico de Hematología', `${hoyLaPaz()}T20:15:00-04:00`);
  const dentro = (p) => {
    const desde = p.desde ? new Date(p.desde) : new Date(Date.now() - 36e5);
    const hasta = p.hasta ? new Date(p.hasta) : new Date(desde.getTime() + (p.dias || 120) * 864e5);
    return estado.eventos.filter((e) => new Date(e.inicio) >= desde && new Date(e.inicio) < hasta)
      .sort((a, b) => new Date(a.inicio) - new Date(b.inicio));
  };
  const groq = (cuerpo) => {
    const ultimo = cuerpo.messages[cuerpo.messages.length - 1];
    if (ultimo.role === 'tool') return { choices: [{ message: { content: ultimo.content } }] };
    const dicho = sinTildes(String(ultimo.content));
    if (dicho.includes('borra')) {
      return { choices: [{ message: { content: '', tool_calls: [{ id: 'l1', type: 'function',
        function: { name: 'borrar_evento', arguments: JSON.stringify({ buscar: 'práctico hematología', dia: hoyLaPaz() }) } }] } }] };
    }
    return { choices: [{ message: { content: 'Hola, soy **Rojo**, tu asistente.' } }] };
  };
  const responder = (p) => {
    if (p.clave !== CLAVE) return { ok: false, error: 'Clave incorrecta.' };
    estado.hecho.push(p);
    switch (p.accion) {
      case 'hola': return { ok: true, version: estado.version, voz: false };
      case 'voz': estado.voces.push(p.voz); return { ok: true, audio: 'AAAA', formato: 'mp3' };
      case 'laptop': return { ok: true, laptop: estado.laptop };
      case 'orden_dejar': estado.ordenes.push({ id: 'o1', texto: p.texto }); return { ok: true, id: 'o1', laptop: estado.laptop };
      case 'orden_ver': return { ok: true, tomada: true, respuesta: 'Poniendo Soda Stereo.', laptop: estado.laptop };
      case 'agenda': return { ok: true, eventos: dentro(p) };
      case 'buscar_evento': {
        const palabras = sinTildes(p.buscar).split(/\s+/).filter((x) => x.length > 2);
        const lista = dentro(p).filter((e) => palabras.some((x) => sinTildes(e.titulo).includes(x)));
        return lista.length ? { ok: true, evento: lista[0], eventos: lista } : { ok: false, error: 'No encontré ese evento.' };
      }
      case 'borrar_evento': {
        const ev = estado.eventos.find((e) => e.id === p.id && e.inicio === p.en);
        if (!ev) return { ok: false, error: 'Ese evento ya cambió o ya no está.' };
        estado.eventos = estado.eventos.filter((e) => e !== ev);
        return { ok: true, evento: ev };
      }
      case 'crear_evento': {
        const ev = agregar(p.titulo, p.inicio, p.fin);
        ev.aviso = p.aviso;
        return { ok: true, evento: ev };
      }
      case 'correos': return { ok: true, correos: [
        { de: '"UNITEPC" <avisos@u.edu>', asunto: 'Suspensión de clases', resumen: 'Mañana no hay clases.' },
        { de: 'Banco <x@banco.com>', asunto: 'Tu extracto', resumen: 'Adjuntamos tu extracto.' }].slice(0, p.max || 5) };
      case 'contactos':
        if (p.guardar) estado.contactos = p.guardar;
        return { ok: true, contactos: estado.contactos };
      case 'groq': return { ok: true, codigo: 200, respuesta: groq(p.cuerpo) };
      default: return { ok: false, error: `No conozco «${p.accion}».` };
    }
  };
  return { estado, responder };
}

async function main() {
  const srv = await servidor();
  const sitio = `http://127.0.0.1:${srv.address().port}`;
  const navegador = await chromium.launch({ args: ['--no-proxy-server'] });
  const contexto = await navegador.newContext({ ...devices['Pixel 7'], locale: 'es-BO', timezoneId: 'America/La_Paz',
    serviceWorkers: 'block' });
  const falso = puenteFalso();
  await contexto.route('https://script.google.com/**', (route) => {
    const pedido = JSON.parse(route.request().postData());
    if (falso.estado.fallarUnaVez && pedido.accion === 'agenda') {          // Google falla un momento
      falso.estado.fallarUnaVez = false;
      return route.abort('failed');
    }
    return route.fulfill({ status: 200, headers: { 'Access-Control-Allow-Origin': '*' }, contentType: 'application/json',
      body: JSON.stringify(falso.responder(pedido)) });
  });
  await contexto.route('https://geocoding-api.open-meteo.com/**', (route) => route.fulfill({ status: 200,
    headers: { 'Access-Control-Allow-Origin': '*' }, contentType: 'application/json',
    body: JSON.stringify({ results: [{ name: 'Cochabamba', latitude: -17.39, longitude: -66.16 }] }) }));
  await contexto.route('https://api.open-meteo.com/**', (route) => route.fulfill({ status: 200,
    headers: { 'Access-Control-Allow-Origin': '*' }, contentType: 'application/json',
    body: JSON.stringify({ current: { time: '2026-11-30T20:00', temperature_2m: 23.6, precipitation: 0, cloud_cover: 40 },
      daily: { temperature_2m_min: [12.2, 11.6], temperature_2m_max: [26.1, 25.4], precipitation_probability_max: [5, 60] },
      hourly: { time: ['2026-11-30T21:00', '2026-11-30T22:00', '2026-11-30T23:00'], temperature_2m: [22, 21, 20],
        precipitation_probability: [0, 10, 70] } }) }));
  await contexto.route('https://aviationweather.gov/**', (route) => route.abort('failed'));   // como si Chrome lo bloqueara
  await contexto.addInitScript(() => {
    window.__dichos = [];
    window.__abiertos = [];
    window.open = (url) => { window.__abiertos.push(url); return null; };
    window.__velocidades = [];
    window.__audios = [];
    window.Audio = class { constructor(src) { this.src = src; }
      play() { window.__audios.push(this.src); setTimeout(() => this.onended && this.onended(), 0); return Promise.resolve(); }
      pause() {} };
    const sintesis = { speak: (u) => { window.__dichos.push(u.text); window.__velocidades.push(u.rate);
      setTimeout(() => u.onend && u.onend(), 0); },
      cancel() {}, getVoices: () => [], addEventListener() {} };
    Object.defineProperty(window, 'speechSynthesis', { value: sintesis });
  });

  const pagina = await contexto.newPage();
  const errores = [];
  pagina.on('pageerror', (e) => errores.push(e.message));
  const preguntar = async (texto) => {
    const antes = await pagina.textContent('#rojo');
    await pagina.fill('#pregunta', texto);
    await pagina.click('#form button[type=submit]');
    await pagina.waitForFunction((a) => {
      const t = document.querySelector('#rojo').textContent;
      return t !== '…' && t !== a && document.body.dataset.estado === 'esperando';
    }, antes, { timeout: 15000 }).catch(() => null);
    return pagina.textContent('#rojo');
  };

  // 1. Sin conectar: la hora sí; la agenda pide conectarse
  await pagina.goto(`${sitio}/rojo-movil/`);
  assert.ok(await pagina.isVisible('#conectar'));
  assert.match(await preguntar('¿Qué hora es?'), /^(Son las|Es la) \d/);
  assert.match(await preguntar('¿Qué tengo hoy?'), /conecta mi celular/);

  // 2. El código QR de la laptop lo conecta (y la clave no queda en la dirección)
  const codigo = Buffer.from(JSON.stringify({ u: PUENTE, k: CLAVE, n: 'doctor', ci: 'Cochabamba', a: 'Rojo' }))
    .toString('base64url');
  await pagina.goto(`${sitio}/rojo-movil/#c=${codigo}`);              // con la app ya abierta (solo cambia el #)
  await pagina.waitForFunction(() => !location.hash, null, { timeout: 5000 });
  assert.strictEqual(new URL(pagina.url()).hash, '');
  assert.match(await pagina.textContent('#rojo'), /^¡Listo, Doctor! Ya estoy conectado/);
  const llaves = await pagina.evaluate(() => Object.keys(localStorage));
  assert.ok(llaves.length && llaves.every((k) => k.startsWith('rojo-movil.')), llaves.join());
  await pagina.waitForSelector('#hoy-lista li');
  assert.match(await pagina.textContent('#hoy-lista'), /20:15\s*Práctico de Hematología/);

  // 3. Atajos: agenda, correos, clima, WhatsApp, música, apps
  assert.strictEqual(await preguntar('¿Qué tengo hoy?'), 'Para hoy tienes 1: a las 8:15 de la noche, Práctico de Hematología.');
  assert.strictEqual(await preguntar('¿Tengo correos nuevos?'),
    'Tienes 2 correos sin leer. 1, de UNITEPC: Suspensión de clases. 2, de Banco: Tu extracto.');
  assert.strictEqual(await preguntar('¿Cómo está el clima?'),
    'En Cochabamba hay 24 grados, parcialmente nublado, sin lluvia. Hoy entre 12 y 26 grados.');
  assert.match(await preguntar('¿Va a llover más tarde?'), /Podría llover desde las 11 de la noche\. Mañana, entre 12 y 25 grados/);
  assert.strictEqual(await preguntar('Mándale a mi mamá que ya salí'),
    'Te dejé el mensaje para Mamá en WhatsApp: «Ya salí». Solo dale enviar.');
  let abiertos = await pagina.evaluate(() => window.__abiertos);
  assert.strictEqual(abiertos.at(-1), 'https://wa.me/59171234567?text=Ya%20sal%C3%AD');
  assert.strictEqual(await pagina.textContent('#acciones a'), 'Abrir WhatsApp');
  assert.strictEqual(await preguntar('Pon música para estudiar'), 'Te abrí YouTube Music con música para estudiar.');
  assert.strictEqual(await preguntar('Abre Focus Flow'), 'Abriendo Focus Flow.');
  abiertos = await pagina.evaluate(() => window.__abiertos);
  assert.strictEqual(abiertos.at(-2), 'https://music.youtube.com/search?q=m%C3%BAsica%20para%20estudiar');
  assert.strictEqual(abiertos.at(-1), `${sitio}/focus-flow/`);

  // 4. El cerebro (Groq por el puente): borrar pregunta antes, y solo borra con «sí»
  assert.strictEqual(await preguntar('Hola Rojo'), 'Hola, soy Rojo, tu asistente.');
  const pregunta = await preguntar('Borra el práctico de hematología de hoy');
  assert.match(pregunta, /^¿Borro «Práctico de Hematología», el \w+ \d+ a las 8:15 de la noche\? Di «sí» para confirmar\.$/);
  assert.strictEqual(falso.estado.eventos.length, 1);
  await preguntar('¿Qué?');                                                // no escuchó bien: eso NO es un «sí»
  assert.strictEqual(falso.estado.eventos.length, 1);
  assert.match(await preguntar('Borra el práctico de hematología de hoy'), /^¿Borro «Práctico de Hematología»/);
  assert.strictEqual(await preguntar('Sí, bórralo'), 'Listo, borré «Práctico de Hematología» de tu agenda.');
  assert.strictEqual(falso.estado.eventos.length, 0);

  // 5. Recordatorio: queda en Google Calendar con aviso a la hora
  assert.match(await preguntar('Recuérdame en 20 minutos sacar la ropa'),
    /^Listo, te aviso (hoy|mañana) a las [\d:]+ (de la \S+|del mediodía): sacar la ropa\. Queda en tu Google Calendar/);
  const recordatorio = falso.estado.eventos.at(-1);
  assert.strictEqual(recordatorio.titulo, '⏰ sacar la ropa');
  assert.strictEqual(recordatorio.aviso, 0);
  assert.ok(Math.abs(new Date(recordatorio.inicio) - (Date.now() + 20 * 60000)) < 90000);

  // 6. Versión 1.1: correos importantes, reintento si Google falla, velocidad de la voz
  assert.strictEqual(await preguntar('¿Tengo correos importantes?'),
    'Tienes 2 importantes sin leer. 1, de UNITEPC: Suspensión de clases. 2, de Banco: Tu extracto.');
  assert.strictEqual(falso.estado.hecho.at(-1).buscar, 'is:unread is:important in:inbox');
  falso.estado.fallarUnaVez = true;
  assert.match(await preguntar('¿Qué tengo mañana?'), /^(No tienes nada en tu calendario para mañana|Para mañana tienes)/);
  assert.strictEqual(falso.estado.fallarUnaVez, false);
  await pagina.evaluate(() => localStorage.setItem('rojo-movil.velocidad', '1.3'));
  await preguntar('¿Qué hora es?');
  assert.ok(Math.abs(await pagina.evaluate(() => window.__velocidades.at(-1)) - 1.3) < 0.001);

  // 6b. Versión 1.3: órdenes a la laptop y la voz de ElevenLabs
  assert.match(await preguntar('En la laptop, pon música de Soda Stereo'), /^Rojo no está prendido en tu laptop/);
  assert.strictEqual(falso.estado.ordenes.length, 0);                    // apagada: no deja la orden
  falso.estado.laptop = { vista: Date.now() };
  assert.match(await preguntar('¿Está prendida mi laptop?'), /^Sí, Rojo está prendido en tu laptop/);
  assert.strictEqual(await preguntar('Rojo, dile a la laptop que abra Word'), 'Tu laptop dice: Poniendo Soda Stereo.');
  assert.strictEqual(falso.estado.ordenes.at(-1).texto, 'Abre Word');
  await pagina.evaluate(() => localStorage.setItem('rojo-movil.voz', JSON.stringify('eleven:voz-de-prueba')));
  const antes = await pagina.evaluate(() => window.__dichos.length);
  await preguntar('¿Qué hora es?');
  assert.strictEqual(falso.estado.voces.at(-1), 'voz-de-prueba');
  assert.strictEqual(await pagina.evaluate(() => window.__audios.at(-1)), 'data:audio/mpeg;base64,AAAA');
  assert.strictEqual(await pagina.evaluate(() => window.__dichos.length), antes);   // no usó la voz del celular
  await pagina.evaluate(() => localStorage.removeItem('rojo-movil.voz'));

  // 7. En la noche, la tarjeta muestra también lo de mañana; si el puente es viejo, avisa cómo actualizarlo
  const manana = new Date(new Date(`${hoyLaPaz()}T12:00:00-04:00`).getTime() + 864e5).toISOString().slice(0, 10);
  falso.estado.eventos.push({ id: 'evm', titulo: 'Clase de Anatomía', inicio: new Date(`${manana}T08:00:00-04:00`).toISOString(),
    fin: new Date(`${manana}T10:00:00-04:00`).toISOString(), todo_el_dia: false });
  falso.estado.version = 1;
  const noche = await contexto.newPage();
  await noche.clock.setFixedTime(new Date(`${hoyLaPaz()}T20:30:00-04:00`));
  await noche.addInitScript(() => localStorage.removeItem('rojo-movil.puente-revisado'));
  await noche.goto(`${sitio}/rojo-movil/`);
  await noche.waitForSelector('#hoy-lista .subtitulo');
  assert.match(await noche.textContent('#hoy-lista'), /Mañana, \S+ \d+\s*08:00\s*Clase de Anatomía/);
  await noche.waitForSelector('#aviso:not(.oculto)');
  assert.match(await noche.textContent('#aviso'), /^Tu puente de Google es viejo \(versión 1\)/);
  await noche.close();

  // 8. Habla lo que responde, sin asteriscos; nada se rompe; nada se sale de la pantalla
  const dichos = await pagina.evaluate(() => window.__dichos.join(' '));
  assert.ok(dichos.includes('Listo, borré «Práctico de Hematología» de tu agenda.') && !dichos.includes('*'));
  assert.deepStrictEqual(errores, []);
  const ancho = await pagina.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  assert.ok(ancho[0] <= ancho[1], `se sale de la pantalla: ${ancho}`);
  if (process.env.CAPTURA) await pagina.screenshot({ path: process.env.CAPTURA, fullPage: true });

  await navegador.close();
  srv.close();
  console.log('celular: todas las pruebas pasaron');
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
