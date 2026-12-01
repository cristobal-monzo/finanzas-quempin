/* Cuenta Microsoft 365 (2026-11-26) -- quién entra al Portal y al Formulador.

   Pedido del usuario: que cada persona entre con su cuenta de QUEMPIN SPA. App «Portal QUEMPIN»
   registrada en Microsoft Entra (un solo inquilino, plataforma «Aplicación de página única»); sus
   direcciones de vuelta son el Portal, el Formulador y http://localhost:8000/. Flujo de código con
   PKCE, sin librería y sin secreto: el identificador de cliente y el de inquilino no son secretos.

   Solo dice QUIÉN es la persona: los datos siguen cifrados con la contraseña del equipo (candado.js).
   La cuenta se recuerda en este navegador (localStorage, común a todo el sitio, también a las
   herramientas abiertas dentro del Portal) por DIAS días; después se vuelve a entrar, casi siempre
   sin escribir nada porque Microsoft recuerda la sesión.

   Una sola copia: el Portal la enlaza (../cuenta.js, que publicar.py copia a gh-pages) y el
   Formulador lleva una copia idéntica (js/cuenta.js): tests/test_cuenta.py las compara. */
var QuempinCuenta = (function () {
  'use strict';
  var INQUILINO = '368afb81-f6a9-4b23-95ff-bd048dca44fd';
  var CLIENTE = '89005ea0-e334-4d8d-8160-2a51ca82abe6';
  var AUTORIDAD = 'https://login.microsoftonline.com/' + INQUILINO + '/oauth2/v2.0/';
  var GUARDADA = 'quempin_cuenta';          // localStorage: la cuenta de este navegador
  var EN_CURSO = 'quempin_cuenta_pkce';     // sessionStorage: lo que la vuelta de Microsoft necesita
  var DIAS = 7;
  var ultimoError = '';

  function b64url(bytes) {
    var bin = '';
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function azar(n) {
    var a = new Uint8Array(n);
    crypto.getRandomValues(a);
    return b64url(a);
  }
  async function desafio(verificador) {
    var h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verificador));
    return b64url(new Uint8Array(h));
  }
  // El contenido de un token (la parte del medio), en UTF-8: los nombres llevan tildes.
  function contenido(token) {
    var p = String(token || '').split('.')[1] || '';
    p = p.replace(/-/g, '+').replace(/_/g, '/');
    while (p.length % 4) p += '=';
    var bin = atob(p);
    var b = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) b[i] = bin.charCodeAt(i);
    return JSON.parse(new TextDecoder().decode(b));
  }
  // Sin tildes, mayúsculas ni signos: «Cristóbal Monzó» y «cristobal.monzo» dan las mismas palabras.
  function palabras(s) {
    return String(s == null ? '' : s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
      .split(/[^a-z0-9]+/).filter(Boolean);
  }
  // La dirección a la que Microsoft devuelve: la carpeta de la página, sin index.html ni lo de después.
  function vueltaPorDefecto() {
    return location.origin + location.pathname.replace(/index\.html$/i, '');
  }

  /* La cuenta de este navegador, o null si no hay o ya venció. */
  function actual() {
    var c = null;
    try { c = JSON.parse(localStorage.getItem(GUARDADA) || 'null'); } catch (e) { c = null; }
    if (!c || typeof c !== 'object' || !c.correo || c.inquilino !== INQUILINO) return null;
    if (!(Date.parse(c.hasta) > Date.now())) return null;
    return c;
  }

  /* Lleva a la página de Microsoft. op.vuelta: la dirección registrada a la que vuelve (por defecto,
     esta página); op.cambiar: deja elegir otra cuenta. Al volver se queda donde estaba (el #). */
  async function entrar(op) {
    op = op || {};
    var vuelta = op.vuelta || vueltaPorDefecto();
    var verificador = azar(48);
    var estadoPedido = azar(16);
    var nonce = azar(16);
    var antes = null;
    try { antes = JSON.parse(localStorage.getItem(GUARDADA) || 'null'); } catch (e) { antes = null; }
    try {
      sessionStorage.setItem(EN_CURSO, JSON.stringify({
        estado: estadoPedido, verificador: verificador, nonce: nonce, vuelta: vuelta,
        hash: location.hash, busqueda: location.search
      }));
    } catch (e) { ultimoError = 'Este navegador no deja guardar datos: no se puede entrar.'; throw new Error(ultimoError); }
    var q = new URLSearchParams({
      client_id: CLIENTE,
      response_type: 'code',
      redirect_uri: vuelta,
      response_mode: 'query',
      scope: 'openid profile email',
      state: estadoPedido,
      nonce: nonce,
      code_challenge: await desafio(verificador),
      code_challenge_method: 'S256'
    });
    if (op.cambiar) q.set('prompt', 'select_account');
    else if (antes && antes.correo) q.set('login_hint', antes.correo);
    location.assign(AUTORIDAD + 'authorize?' + q.toString());
  }

  /* La vuelta de Microsoft (?code=...&state=...): se limpia la dirección en el acto (para que nada más la
     lea) y se cambia el código por el token. Promesa con la cuenta, o null si no era una vuelta. */
  function completar() {
    var q = new URLSearchParams(location.search);
    if (!q.has('state') || !(q.has('code') || q.has('error'))) return Promise.resolve(null);
    var pedido = null;
    try { pedido = JSON.parse(sessionStorage.getItem(EN_CURSO) || 'null'); } catch (e) { pedido = null; }
    try { sessionStorage.removeItem(EN_CURSO); } catch (e) { /* nada */ }
    var codigo = q.get('code');
    var error = q.get('error_description') || q.get('error');
    var estadoVuelta = q.get('state');
    var limpia = location.pathname + (pedido ? pedido.busqueda || '' : '') + (pedido ? pedido.hash || '' : location.hash);
    try { history.replaceState(history.state, '', limpia); } catch (e) { /* nada */ }
    if (!pedido || pedido.estado !== estadoVuelta) {
      ultimoError = 'La respuesta de Microsoft no corresponde a este navegador. Vuelve a entrar.';
      return Promise.resolve(null);
    }
    if (error) {
      ultimoError = 'Microsoft no dejó entrar: ' + String(error).split(/\r?\n/)[0];
      return Promise.resolve(null);
    }
    var cuerpo = new URLSearchParams({
      client_id: CLIENTE, grant_type: 'authorization_code', code: codigo,
      redirect_uri: pedido.vuelta, code_verifier: pedido.verificador, scope: 'openid profile email'
    });
    return fetch(AUTORIDAD + 'token', { method: 'POST', body: cuerpo })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        if (!res.ok || !res.j.id_token) throw new Error(res.j.error_description || res.j.error || 'sin token');
        var t = contenido(res.j.id_token);
        if (t.aud !== CLIENTE || t.tid !== INQUILINO || t.nonce !== pedido.nonce) throw new Error('el token no es de esta aplicación');
        var ahora = new Date();
        var c = {
          nombre: String(t.name || ''),
          correo: String(t.preferred_username || t.email || '').toLowerCase(),
          id: String(t.oid || ''),
          inquilino: INQUILINO,
          desde: ahora.toISOString(),
          hasta: new Date(ahora.getTime() + DIAS * 864e5).toISOString()
        };
        if (!c.correo) throw new Error('la cuenta no trae su correo');
        localStorage.setItem(GUARDADA, JSON.stringify(c));
        ultimoError = '';
        return c;
      })
      .catch(function (e) {
        ultimoError = 'No se pudo terminar de entrar: ' + String(e && e.message || e).split(/\r?\n/)[0];
        return null;
      });
  }

  /* Olvida la cuenta en este navegador. op.microsoft: además cierra la sesión de Microsoft (un equipo
     compartido) y vuelve a op.vuelta. */
  function salir(op) {
    op = op || {};
    try { localStorage.removeItem(GUARDADA); } catch (e) { /* nada */ }
    if (op.microsoft) {
      location.assign(AUTORIDAD + 'logout?post_logout_redirect_uri=' + encodeURIComponent(op.vuelta || vueltaPorDefecto()));
    }
  }

  /* Las iniciales del equipo que corresponden a la cuenta, o ''. nombres: {"CM": "Cristóbal Monzó", ...}
     (el registro del Portal). asignadas: {"correo": "CM"} (lo que fijó un administrador) manda. Si no,
     la persona cuyas palabras del nombre están todas en el nombre de la cuenta o en su correo. */
  function iniciales(cuenta, nombres, asignadas) {
    if (!cuenta) return '';
    var correo = String(cuenta.correo || '').toLowerCase();
    if (asignadas && typeof asignadas === 'object' && asignadas[correo]) return String(asignadas[correo]).toUpperCase();
    var tiene = palabras(cuenta.nombre).concat(palabras(correo.split('@')[0]));
    var hallada = '';
    Object.keys(nombres || {}).forEach(function (ini) {
      var p = palabras(nombres[ini]);
      if (p.length && p.every(function (w) { return tiene.indexOf(w) >= 0; })) hallada = hallada ? '?' : ini;
    });
    return hallada === '?' ? '' : hallada;     // dos personas posibles: que lo fije un administrador
  }

  var listo = completar();
  return {
    actual: actual,
    entrar: entrar,
    salir: salir,
    iniciales: iniciales,
    listo: listo,                            // promesa: termina la vuelta de Microsoft, si la hubo
    error: function () { return ultimoError; },
    GUARDADA: GUARDADA,
    CLIENTE: CLIENTE,
    INQUILINO: INQUILINO
  };
})();
