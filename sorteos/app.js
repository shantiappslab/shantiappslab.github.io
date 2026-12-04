// Web de sorteos: lo que no puede ir en el HTML estático (sorteos/bot/genera_web.py).
// - Pestañas, buscador y fechas relativas («Termina en 3 días»).
// - Votos (temperatura): lectura pública por la API REST de Firestore (sin clave) y voto con cuenta.
// - Cuenta con Firebase Authentication (Google o correo verificado), cargada de gstatic solo al necesitarla.
//   Igual que la web de PiriSnow: las escrituras van por REST con el token de la cuenta y las reglas
//   (sorteos/firebase/firestore.rules) comprueban un voto por cuenta y que el contador cuadre.
// Sin proyecto de Firebase configurado (sorteos/web.json), la web funciona igual pero sin votos.
(() => {
  const C = JSON.parse(document.getElementById('cfg').textContent);
  const API = 'https://firestore.googleapis.com/v1';
  const DOCS = `projects/${C.proyecto}/databases/(default)/documents`;
  const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
  const MIN_CONTRASENA = 6;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const memoria = {
    get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin memoria local */ } },
  };
  const datosEl = document.getElementById('datos');
  const datos = datosEl ? JSON.parse(datosEl.textContent) : [];
  const porId = Object.fromEntries(datos.map((d) => [d.id, d]));
  const estado = { usuario: null, grados: {}, vista: 'activos', pendiente: null };
  const HOY = new Date().toLocaleDateString('sv-SE');

  // ── Avisos cortos ──────────────────────────────────────────────────────
  let reloj;
  function avisa(texto) {
    const t = $('#toast');
    t.textContent = texto; t.hidden = false; t.classList.add('visto');
    clearTimeout(reloj);
    reloj = setTimeout(() => { t.classList.remove('visto'); setTimeout(() => { t.hidden = true; }, 300); }, 3800);
  }

  // ── Fechas relativas ───────────────────────────────────────────────────
  const dias = (iso) => Math.round((new Date(iso) - new Date(HOY)) / 86400000);
  const corta = (iso) => { const [, m, d] = iso.split('-').map(Number); return `${d} de ${MESES[m - 1]}`; };
  function fechas() {
    $$('.cuando[data-fin]').forEach((el) => {
      if (el.dataset.estado !== 'activo') return;
      const d = dias(el.dataset.fin);
      el.classList.toggle('urgente', d >= 0 && d <= 2);
      el.textContent = d < 0 ? `Terminó el ${corta(el.dataset.fin)}` : d === 0 ? '¡Termina hoy!'
        : d === 1 ? 'Termina mañana' : `Termina en ${d} días (${corta(el.dataset.fin)})`;
    });
  }

  // ── Lista: pestañas, buscador y orden por temperatura ──────────────────
  const lista = $('#lista'), acabados = $('.acabados'), buscar = $('#buscar');
  function pinta() {
    if (!lista) return;
    const q = (buscar?.value || '').trim().toLowerCase();
    const coincide = (d) => !q || `${d.titulo} ${d.premio} ${d.organizador}`.toLowerCase().includes(q);
    const grados = (id) => estado.grados[id] || 0;
    const tarjetas = $$(':scope > .tarjeta', lista);
    tarjetas.sort((a, b) => {
      const x = porId[a.dataset.id], y = porId[b.dataset.id];
      if (estado.vista === 'nuevos') return y.creado.localeCompare(x.creado) || grados(b.dataset.id) - grados(a.dataset.id);
      return grados(b.dataset.id) - grados(a.dataset.id) || x.fecha_fin.localeCompare(y.fecha_fin);
    }).forEach((t) => lista.append(t));
    let visibles = 0;
    tarjetas.forEach((t) => {
      const d = porId[t.dataset.id];
      let ver = !!d && coincide(d) && estado.vista !== 'finalizados';
      if (ver && estado.vista === 'pronto') ver = dias(d.fecha_fin) <= 7;
      if (ver && estado.vista === 'nuevos') ver = dias(d.creado) >= -3;
      t.hidden = !ver; visibles += ver;
    });
    let vacio = $(':scope > .vacio', lista);
    if (!vacio) { vacio = document.createElement('p'); vacio.className = 'vacio'; lista.append(vacio); }
    let acabadosVisibles = 0;
    if (acabados) {
      acabados.hidden = estado.vista !== 'activos' && estado.vista !== 'finalizados';
      $$('.tarjeta', acabados).forEach((t) => { const d = porId[t.dataset.id]; t.hidden = !d || !coincide(d); acabadosVisibles += !t.hidden; });
    }
    vacio.textContent = estado.vista === 'finalizados' ? 'No hay sorteos terminados hace poco.' : 'No hay sorteos en esta vista.';
    vacio.hidden = estado.vista === 'finalizados' ? acabadosVisibles > 0 : visibles > 0;
  }
  $$('.pestanas button').forEach((b) => b.addEventListener('click', () => {
    $$('.pestanas button').forEach((x) => x.classList.toggle('activo', x === b));
    estado.vista = b.dataset.vista; pinta();
  }));
  buscar?.addEventListener('input', pinta);

  // ── Votos ──────────────────────────────────────────────────────────────
  const misVotos = () => (estado.usuario ? memoria.get('sv-votos-' + estado.usuario.uid, {}) : {});
  function pintaVotos() {
    const mios = misVotos();
    $$('.temp[data-id]').forEach((w) => {
      const id = w.dataset.id, g = estado.grados[id] || 0;
      $('b', w).textContent = g + '°';
      w.classList.toggle('caliente', g >= 5); w.classList.toggle('frio', g < 0);
      $$('button', w).forEach((b) => b.classList.toggle('mio', mios[id] === Number(b.dataset.voto)));
    });
  }

  async function peticion(camino, { metodo = 'GET', cuerpo = null, cuenta = false } = {}) {
    const h = { 'Content-Type': 'application/json' };
    if (cuenta) h.Authorization = 'Bearer ' + await estado.usuario.getIdToken();
    const r = await fetch(`${API}/${camino}`, { method: metodo, headers: h, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
    const texto = await r.text();
    if (!r.ok) { const e = new Error(texto); e.codigo = r.status; throw e; }
    return texto ? JSON.parse(texto) : {};
  }

  async function leeVotos() {
    if (!C.proyecto) return;
    try {
      let token = '';
      do {
        const r = await peticion(`${DOCS}/sorteos?pageSize=300&mask.fieldPaths=grados${token ? '&pageToken=' + encodeURIComponent(token) : ''}`);
        (r.documents || []).forEach((d) => { estado.grados[d.name.split('/').pop()] = Number(d.fields?.grados?.integerValue || 0); });
        token = r.nextPageToken || '';
      } while (token);
      pintaVotos(); pinta();
    } catch (e) { /* sin votos: la lista sigue igual */ }
  }

  async function vota(id, valor) {
    const uid = estado.usuario.uid, mios = misVotos(), antes = mios[id] || 0;
    if (antes === valor) return;
    const cambio = valor - antes;
    const voto = { update: { name: `${DOCS}/sorteos/${id}/votos/${uid}`, fields: { valor: { integerValue: String(valor) } } } };
    if (antes === 0) { voto.currentDocument = { exists: false }; voto.updateTransforms = [{ fieldPath: 'creado', setToServerValue: 'REQUEST_TIME' }]; }
    else { voto.currentDocument = { exists: true }; voto.updateMask = { fieldPaths: ['valor'] }; }
    // El contador del sorteo se crea con el primer voto (por eso no lleva condición de existir).
    const contador = { update: { name: `${DOCS}/sorteos/${id}`, fields: {} }, updateMask: { fieldPaths: [] },
      updateTransforms: [{ fieldPath: 'grados', increment: { integerValue: String(cambio) } }] };
    try {
      await peticion(`${DOCS}:commit`, { metodo: 'POST', cuerpo: { writes: [voto, contador] }, cuenta: true });
      mios[id] = valor; memoria.set('sv-votos-' + uid, mios);
      estado.grados[id] = (estado.grados[id] || 0) + cambio;
      pintaVotos(); pinta();
    } catch (e) {
      if (antes === 0 && (e.codigo === 409 || /ALREADY_EXISTS|FAILED_PRECONDITION/.test(e.message))) avisa('Ya habías votado este sorteo.');
      else avisa('No se ha podido guardar el voto. Prueba otra vez en un momento.');
    }
  }

  document.addEventListener('click', (ev) => {
    const b = ev.target.closest('.temp button[data-voto]');
    if (b) { const id = b.closest('.temp').dataset.id, v = Number(b.dataset.voto); requiere(() => vota(id, v)); return; }
    const m = ev.target.closest('[data-com]');
    if (m) {
      const cid = m.closest('.comentario').dataset.cid;
      if (m.dataset.com === 'borra') borraComentario(cid);
      else requiere(() => denuncia(cid), 'Entra para denunciar un comentario.');
      return;
    }
    const c = ev.target.closest('[data-accion]');
    if (c) { ev.preventDefault(); accionCuenta(c.dataset.accion); }
  });

  // ── Comunidad: comentarios, denuncias y propuestas ─────────────────────
  // El bot (sorteos/bot/comunidad.py) publica cada hora en datos/comunidad.json los comentarios ocultos y cuántos
  // tiene cada sorteo; así la lista no tiene que leer Firestore para mostrar los contadores.
  const comunidad = { ocultos: new Set(), num: {} };
  const ENLACE = /(https?:\/\/|www\.|[a-z0-9-]+\.(com|es|net|org|io|ly|me|co|info|xyz|top)(\/|\s|$))/i;
  const secCom = $('#comentarios');
  let comentarios = [];

  async function leeComunidad() {
    try {
      const r = await fetch('/sorteos/datos/comunidad.json?h=' + Math.floor(Date.now() / 600000));
      if (!r.ok) return;
      const j = await r.json();
      comunidad.ocultos = new Set(j.ocultos || []); comunidad.num = j.comentarios || {};
      $$('.n-com[data-id]').forEach((a) => {
        const n = comunidad.num[a.dataset.id] || 0;
        a.hidden = !n; a.textContent = `· 💬 ${n}`; a.title = n === 1 ? '1 comentario' : `${n} comentarios`;
      });
    } catch (e) { /* sin datos de la comunidad */ }
  }

  function idAleatorio() {
    const letras = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
    return Array.from(crypto.getRandomValues(new Uint8Array(20)), (n) => letras[n % letras.length]).join('');
  }
  // limites/{uid}.campo = hora del servidor, en la misma operación que el comentario o la propuesta (anti-spam).
  const marcaLimite = (uid, campo) => ({ update: { name: `${DOCS}/limites/${uid}`, fields: {} }, updateMask: { fieldPaths: [] },
    updateTransforms: [{ fieldPath: campo, setToServerValue: 'REQUEST_TIME' }] });
  const nuevo = (camino, campos) => ({ update: { name: `${DOCS}/${camino}`, fields: Object.fromEntries(Object.entries(campos).map(([k, v]) => [k, { stringValue: v }])) },
    currentDocument: { exists: false }, updateTransforms: [{ fieldPath: 'creado', setToServerValue: 'REQUEST_TIME' }] });
  const valorCampo = (f) => (f ? (f.stringValue ?? f.integerValue ?? f.timestampValue ?? null) : null);
  async function consulta(campo, valor) {
    const r = await peticion(`${DOCS}:runQuery`, { metodo: 'POST', cuerpo: { structuredQuery: { from: [{ collectionId: 'comentarios' }],
      where: { fieldFilter: { field: { fieldPath: campo }, op: 'EQUAL', value: { stringValue: valor } } }, limit: 500 } } });
    return r.filter((x) => x.document).map((x) => ({ id: x.document.name.split('/').pop(), camino: x.document.name,
      ...Object.fromEntries(Object.entries(x.document.fields || {}).map(([k, v]) => [k, valorCampo(v)])) }));
  }

  function cuandoFue(iso) {
    if (!iso) return '';
    const s = (Date.now() - new Date(iso)) / 1000;
    if (s < 90) return 'ahora mismo';
    if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
    if (s < 86400) return `hace ${Math.floor(s / 3600)} h`;
    const d = Math.floor(s / 86400);
    return d === 1 ? 'ayer' : d < 30 ? `hace ${d} días` : new Date(iso).toLocaleDateString('es-ES');
  }

  async function leeComentarios() {
    if (!secCom) return;
    if (!C.proyecto) { secCom.hidden = true; return; }
    try {
      const denunciados = new Set(memoria.get('sv-denunciados', []));
      comentarios = (await consulta('sorteo', secCom.dataset.id))
        .filter((c) => !comunidad.ocultos.has(c.id) && !denunciados.has(c.id))
        .sort((a, b) => (a.creado || '').localeCompare(b.creado || ''));
      pintaComentarios();
    } catch (e) { $('#lista-comentarios').innerHTML = '<p class="nota">No se han podido cargar los comentarios.</p>'; }
  }

  function pintaComentarios() {
    if (!secCom) return;
    const uid = registrado(estado.usuario) ? estado.usuario.uid : null;
    $('h2', secCom).textContent = comentarios.length ? `Comentarios (${comentarios.length})` : 'Comentarios';
    $('#lista-comentarios').innerHTML = comentarios.length ? comentarios.map((c) => `<div class="comentario" data-cid="${esc(c.id)}">`
      + `<p class="com-cab"><b>${esc(c.nombre)}</b> · <span>${esc(cuandoFue(c.creado))}</span> · `
      + (uid && c.uid === uid ? '<button type="button" class="enllac" data-com="borra">Borrar</button>'
        : '<button type="button" class="enllac" data-com="denuncia">Denunciar</button>')
      + `</p><p class="com-texto">${esc(c.texto)}</p></div>`).join('')
      : '<p class="nota">Todavía no hay comentarios. ¿Has participado? Cuenta qué tal: si es fácil, si funciona el formulario o si alguien ha ganado.</p>';
    const nombre = $('#form-comentario [name=nombre]');
    if (nombre && !nombre.value) {
      const u = estado.usuario;
      nombre.value = memoria.get('sv-nombre', '') || (registrado(u) ? (u.displayName || (u.email || '').split('@')[0]) : '');
    }
  }

  async function publicaComentario(form) {
    const err = (t) => { $('#com-error').textContent = t; };
    const texto = form.texto.value.trim(), nombre = form.nombre.value.trim().slice(0, 40);
    if (texto.length < 2) { err('Escribe tu comentario.'); return; }
    if (!nombre) { err('Pon un nombre público (puede ser un apodo).'); return; }
    if (ENLACE.test(texto) || ENLACE.test(nombre)) { err('Los comentarios no pueden llevar enlaces ni direcciones web.'); return; }
    const uid = estado.usuario.uid, boton = form.querySelector('[type=submit]');
    boton.disabled = true;
    try {
      memoria.set('sv-nombre', nombre);
      const doc = nuevo(`comentarios/${idAleatorio()}`, { sorteo: secCom.dataset.id, uid, nombre, texto });
      await peticion(`${DOCS}:commit`, { metodo: 'POST', cuerpo: { writes: [doc, marcaLimite(uid, 'comentario')] }, cuenta: true });
      form.texto.value = ''; err('');
      avisa('Comentario publicado. ¡Gracias!');
      await leeComentarios();
    } catch (e) {
      err(e.codigo === 403 ? 'Espera medio minuto entre un comentario y otro (y recuerda: sin enlaces).'
        : 'No se ha podido publicar. Prueba otra vez en un momento.');
    } finally { boton.disabled = false; }
  }

  async function borraComentario(cid) {
    try {
      await peticion(`${DOCS}/comentarios/${cid}`, { metodo: 'DELETE', cuenta: true });
      avisa('Comentario borrado.'); await leeComentarios();
    } catch (e) { avisa('No se ha podido borrar el comentario.'); }
  }

  async function denuncia(cid) {
    const uid = estado.usuario.uid;
    const ocultar = () => {
      memoria.set('sv-denunciados', [...new Set([...memoria.get('sv-denunciados', []), cid])].slice(-300));
      comentarios = comentarios.filter((c) => c.id !== cid); pintaComentarios();
    };
    try {
      await peticion(`${DOCS}:commit`, { metodo: 'POST', cuerpo: { writes: [nuevo(`denuncias/${cid}_${uid}`, { comentario: cid, uid })] }, cuenta: true });
      ocultar(); avisa('Gracias: lo revisaremos. Ya no te lo mostramos.');
    } catch (e) {
      if (e.codigo === 409 || /ALREADY_EXISTS/.test(e.message)) { ocultar(); avisa('Ya lo habías denunciado.'); }
      else avisa('No se ha podido enviar la denuncia.');
    }
  }

  const formCom = $('#form-comentario');
  formCom?.addEventListener('submit', (ev) => {
    ev.preventDefault();
    requiere(() => publicaComentario(formCom), 'Entra para comentar: así cada comentario tiene detrás una persona y no hay spam.');
  });

  const formProp = $('#form-propuesta');
  async function enviaPropuesta(form) {
    const err = (t) => { $('#propuesta-error').textContent = t; };
    let url = form.url.value.trim();
    const nota = form.nota.value.trim().slice(0, 500);
    if (url && !/^https?:\/\//i.test(url)) url = 'https://' + url;
    let valida = false;
    try { valida = ['http:', 'https:'].includes(new URL(url).protocol) && !/\s/.test(url) && url.length >= 12 && url.length <= 500; } catch (e) { valida = false; }
    if (!valida) { err('Revisa el enlace: tiene que ser la dirección de la web del sorteo o de sus bases.'); return; }
    const uid = estado.usuario.uid, boton = form.querySelector('[type=submit]');
    boton.disabled = true;
    try {
      const doc = nuevo(`propuestas/${idAleatorio()}`, { url, nota, uid });
      await peticion(`${DOCS}:commit`, { metodo: 'POST', cuerpo: { writes: [doc, marcaLimite(uid, 'propuesta')] }, cuenta: true });
      form.reset(); err(''); $('#propuesta-ok').hidden = false;
    } catch (e) {
      err(e.codigo === 403 ? 'Espera un minuto entre una propuesta y otra.' : 'No se ha podido enviar. Prueba otra vez en un momento.');
    } finally { boton.disabled = false; }
  }
  formProp?.addEventListener('submit', (ev) => {
    ev.preventDefault(); $('#propuesta-ok').hidden = true;
    requiere(() => enviaPropuesta(formProp), 'Entra para proponer un sorteo: así evitamos el spam.');
  });

  // Borrar la cuenta: sus comentarios y propuestas, y después la cuenta. Los votos quedan solo como parte de la suma.
  async function borraCuenta() {
    const u = estado.usuario;
    const mias = async (coleccion) => {
      const r = await peticion(`${DOCS}:runQuery`, { metodo: 'POST', cuerpo: { structuredQuery: { from: [{ collectionId: coleccion }],
        where: { fieldFilter: { field: { fieldPath: 'uid' }, op: 'EQUAL', value: { stringValue: u.uid } } }, limit: 500 } } });
      return r.filter((x) => x.document).map((x) => x.document.name);
    };
    for (const camino of [...await mias('comentarios'), ...await mias('propuestas')]) {
      await peticion(camino, { metodo: 'DELETE', cuenta: true });
    }
    await A.deleteUser(u);
    ['sv-votos-' + u.uid, 'sv-nombre', 'sv-sesion'].forEach((k) => { try { localStorage.removeItem(k); } catch (e) { /* nada */ } });
  }

  // ── Cuenta (Firebase Authentication) ───────────────────────────────────
  let A = null;
  const registrado = (u) => !!u && !u.isAnonymous && u.emailVerified;
  async function auth() {
    if (A || !C.clave) return A;
    const base = `https://www.gstatic.com/firebasejs/${C.version}/`;
    const [app, au] = await Promise.all([import(base + 'firebase-app.js'), import(base + 'firebase-auth.js')]);
    const a = au.getAuth(app.initializeApp({ apiKey: C.clave, authDomain: `${C.proyecto}.firebaseapp.com`, projectId: C.proyecto }));
    a.languageCode = 'es';
    A = { a, ...au };
    await new Promise((listo) => {
      let primero = true;
      au.onAuthStateChanged(a, (u) => {
        estado.usuario = registrado(u) ? u : (u || null);
        pintaCabecera(); pintaVotos(); pintaComentarios();
        if ($('#dlg-cuenta').open) pintaCuenta();
        if (primero) { primero = false; listo(); }
      });
    });
    return A;
  }
  function pintaCabecera() {
    const u = estado.usuario, nombre = registrado(u) ? (u.displayName || u.email || '').split(/[ @]/)[0] : '';
    memoria.set('sv-sesion', !!nombre);
    $$('.cab-cuenta span').forEach((s) => { s.textContent = nombre || 'Entrar'; });
  }

  function abre(d) { if (!d.open) d.showModal(); }
  $('#dlg-cuenta').addEventListener('click', (e) => { if (e.target.id === 'dlg-cuenta') e.target.close(); });

  async function requiere(accion, texto = 'Entra para votar: así cada persona cuenta una sola vez.') {
    if (!C.clave) { mensaje = ''; pintaCuenta(); abre($('#dlg-cuenta')); return; }
    await auth();
    if (!registrado(estado.usuario)) { estado.pendiente = accion; abreCuenta(texto); return; }
    accion();
  }
  function sigue() {
    const p = estado.pendiente;
    estado.pendiente = null;
    if (p && registrado(estado.usuario)) p();
  }

  let modo = 'entra', mensaje = '', confirmaBorrar = false;
  function errorCuenta(e) {
    const c = (e && e.code) || '';
    if (c === 'auth/email-already-in-use') return 'Ya hay una cuenta con este correo. Entra con tu contraseña.';
    if (c === 'auth/invalid-email' || c === 'auth/missing-email') return 'Revisa el correo.';
    if (c === 'auth/weak-password' || c === 'auth/missing-password') return `La contraseña necesita al menos ${MIN_CONTRASENA} caracteres.`;
    if (/invalid-credential|wrong-password|user-not-found|invalid-login-credentials/.test(c)) return 'El correo o la contraseña no son correctos.';
    if (c === 'auth/too-many-requests') return 'Demasiados intentos. Espera un poco y vuelve a probar.';
    if (c === 'auth/popup-blocked') return 'El navegador ha bloqueado la ventana de Google. Permite las ventanas emergentes y vuelve a probar.';
    return 'No se ha podido conectar. Prueba otra vez en un momento.';
  }
  function abreCuenta(texto) {
    mensaje = texto || '';
    pintaCuenta(); abre($('#dlg-cuenta'));
    if (C.clave && !A) auth().then(pintaCuenta);
  }

  const GOOGLE = '<svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3.1 0 5.8 1.2 7.9 3.1l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-8l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>';
  const PRIVACIDAD = '<p class="nota">Guardamos tu correo, tus votos y lo que publicas. <a href="/sorteos/privacidad/">Privacidad</a></p>';

  function pintaCuenta() {
    const cos = $('#cuenta-cos'), u = estado.usuario;
    if (!C.clave) {
      cos.innerHTML = '<h2>Votos y cuentas, muy pronto</h2><p class="dlg-sub">Estamos preparando las cuentas para que puedas votar los sorteos y hacer que los mejores suban. Mientras tanto, la lista se ordena por los que terminan antes.</p>'
        + '<div class="dlg-botons"><button type="button" class="boto-pri" data-accion="cierra">Entendido</button></div>';
      return;
    }
    if (u && !registrado(u)) {
      cos.innerHTML = `<h2>Confirma tu correo</h2><p class="dlg-sub">Te hemos enviado un enlace a ${esc(u.email || '')}. Ábrelo y vuelve aquí.</p>`
        + `<p class="dlg-error" id="cuenta-error" role="alert">${esc(mensaje)}</p>`
        + '<div class="dlg-botons"><button type="button" class="boto-pri" data-accion="verificado">Ya lo he confirmado</button>'
        + '<button type="button" class="boto-lleu" data-accion="reenvia">Reenviar el correo</button>'
        + '<button type="button" class="boto-lleu" data-accion="sal">Salir</button></div>';
      return;
    }
    if (u && confirmaBorrar) {
      cos.innerHTML = '<h2>¿Borrar tu cuenta?</h2><p class="dlg-sub">Se borran tu cuenta, tus comentarios y tus propuestas. '
        + 'Tus votos se quedan solo como parte de la suma, sin ningún dato tuyo. No se puede deshacer.</p>'
        + `<p class="dlg-error" id="cuenta-error" role="alert">${esc(mensaje)}</p>`
        + '<div class="dlg-botons"><button type="button" class="boto-pri boto-peligro" data-accion="borra-si">Sí, borrar mi cuenta</button>'
        + '<button type="button" class="boto-lleu" data-accion="borra-no">Cancelar</button></div>';
      return;
    }
    if (u) {
      cos.innerHTML = `<h2>Tu cuenta</h2><p class="dlg-sub">Has entrado como <strong>${esc(u.email || u.displayName || '')}</strong>. `
        + 'Puedes votar, comentar y <a href="/sorteos/proponer/">proponer sorteos</a>.</p>'
        + `<p class="dlg-error" id="cuenta-error" role="alert">${esc(mensaje)}</p>${PRIVACIDAD}`
        + '<div class="dlg-botons"><button type="button" class="boto-pri" data-accion="cierra">Cerrar</button>'
        + '<button type="button" class="boto-lleu" data-accion="sal">Salir</button></div>'
        + '<p class="dlg-enllacos"><button type="button" class="enllac" data-accion="borra-cuenta">Borrar mi cuenta</button></p>';
      return;
    }
    const crea = modo === 'crea';
    cos.innerHTML = `<h2>${crea ? 'Crea tu cuenta' : 'Entra'}</h2><p class="dlg-sub">${esc(mensaje || 'Con una cuenta puedes votar los sorteos, comentar y proponer sorteos nuevos.')}</p>`
      + `<button type="button" class="boto-google" data-accion="google">${GOOGLE}Continuar con Google</button><p class="separador">o con tu correo</p>`
      + '<form id="form-cuenta" class="formulario" novalidate><label>Correo<input type="email" name="correo" autocomplete="email" required></label>'
      + `<label>Contraseña<input type="password" name="contrasena" autocomplete="${crea ? 'new-password' : 'current-password'}" minlength="${MIN_CONTRASENA}" required></label>`
      + '<p class="dlg-error" id="cuenta-error" role="alert"></p>'
      + `<button class="boto-pri" type="submit">${crea ? 'Crear cuenta' : 'Entrar'}</button></form>`
      + `<p class="dlg-enllacos"><button type="button" class="enllac" data-accion="modo">${crea ? 'Ya tengo cuenta' : 'Crear una cuenta nueva'}</button>`
      + (crea ? '' : ' · <button type="button" class="enllac" data-accion="olvidada">He olvidado la contraseña</button>') + '</p>' + PRIVACIDAD;
    $('#form-cuenta').addEventListener('submit', (ev) => { ev.preventDefault(); enviaCuenta(ev.target); });
  }

  async function accionCuenta(accion) {
    const err = (t) => { const p = $('#cuenta-error'); if (p) p.textContent = t; };
    if (accion === 'cuenta') { abreCuenta(''); return; }
    if (accion === 'cierra') { $('#dlg-cuenta').close(); return; }
    if (!A) await auth();
    if (!A) return;
    try {
      if (accion === 'google') {
        await A.signInWithPopup(A.a, new A.GoogleAuthProvider());
        estado.usuario = A.a.currentUser; pintaCabecera(); pintaVotos();
        $('#dlg-cuenta').close(); sigue();
      } else if (accion === 'modo') { modo = modo === 'crea' ? 'entra' : 'crea'; mensaje = ''; pintaCuenta(); }
      else if (accion === 'olvidada') {
        const correo = $('#form-cuenta [name=correo]').value.trim();
        if (!correo) { err('Escribe tu correo arriba y vuelve a pulsar.'); return; }
        try { await A.sendPasswordResetEmail(A.a, correo); } catch (e) { if (e.code === 'auth/invalid-email') { err('Revisa el correo.'); return; } }
        err('Si hay una cuenta con ese correo, te llegará un enlace para cambiar la contraseña.');
      } else if (accion === 'reenvia') { await A.sendEmailVerification(estado.usuario); mensaje = 'Correo reenviado.'; pintaCuenta(); }
      else if (accion === 'verificado') {
        await estado.usuario.reload();
        if (!estado.usuario.emailVerified) { mensaje = 'Todavía no consta como confirmado. Abre el enlace del correo.'; pintaCuenta(); return; }
        await estado.usuario.getIdToken(true);
        estado.usuario = A.a.currentUser; pintaCabecera(); pintaVotos();
        $('#dlg-cuenta').close(); sigue();
      } else if (accion === 'sal') { await A.signOut(A.a); mensaje = ''; pintaCabecera(); pintaVotos(); pintaComentarios(); pintaCuenta(); }
      else if (accion === 'borra-cuenta') { confirmaBorrar = true; mensaje = ''; pintaCuenta(); }
      else if (accion === 'borra-no') { confirmaBorrar = false; mensaje = ''; pintaCuenta(); }
      else if (accion === 'borra-si') {
        try {
          await borraCuenta();
          confirmaBorrar = false; estado.usuario = null; mensaje = '';
          pintaCabecera(); pintaVotos(); await leeComentarios(); $('#dlg-cuenta').close();
          avisa('Tu cuenta se ha borrado.');
        } catch (e) {
          confirmaBorrar = false;
          mensaje = e && e.code === 'auth/requires-recent-login'
            ? 'Por seguridad, sal, vuelve a entrar y repite «Borrar mi cuenta» (tus comentarios ya se han borrado).'
            : 'No se ha podido borrar la cuenta. Prueba otra vez o escríbenos a shantiappslab@gmail.com.';
          pintaCuenta();
        }
      }
    } catch (e) {
      if (e && (e.code === 'auth/popup-closed-by-user' || e.code === 'auth/cancelled-popup-request')) return;
      err(errorCuenta(e));
    }
  }

  async function enviaCuenta(form) {
    const correo = form.correo.value.trim(), contrasena = form.contrasena.value;
    const err = (t) => { $('#cuenta-error').textContent = t; };
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(correo)) { err('Revisa el correo.'); return; }
    if (contrasena.length < MIN_CONTRASENA) { err(`La contraseña necesita al menos ${MIN_CONTRASENA} caracteres.`); return; }
    const boton = form.querySelector('[type=submit]');
    boton.disabled = true;
    try {
      if (modo === 'crea') {
        const r = await A.createUserWithEmailAndPassword(A.a, correo, contrasena);
        await A.sendEmailVerification(r.user);
        estado.usuario = r.user; mensaje = ''; pintaCuenta();
      } else {
        const r = await A.signInWithEmailAndPassword(A.a, correo, contrasena);
        estado.usuario = r.user;
        if (!registrado(r.user)) { mensaje = ''; pintaCuenta(); return; }
        pintaCabecera(); pintaVotos();
        $('#dlg-cuenta').close(); sigue();
      }
    } catch (e) { err(errorCuenta(e)); } finally { boton.disabled = false; }
  }

  // ── Arranque ───────────────────────────────────────────────────────────
  fechas(); pinta();
  leeVotos();
  leeComunidad().then(leeComentarios);
  // Si ya había entrado antes, recupera la sesión sin esperar a que pulse nada.
  if (C.clave && memoria.get('sv-sesion', false)) auth();
})();
