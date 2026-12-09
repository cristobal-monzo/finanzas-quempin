/* fichas.js — El N° del proyecto como ficha en los tableros (2026-12-09, pedido del usuario, maqueta A).
   Una sola copia: candado.incrustar() la mete en cada tablero, junto a numeros.js. Solo actúa si el <html> lleva
   data-fichas (Centro de Costos, Análisis Financiero, Flujo de Caja): ahí un proyecto se escribe «289 - Piping
   hidrógeno» (TAG - apodo) en tablas, menús y textos. Este script lo muestra como una ficha «289» antes del nombre
   «Piping hidrógeno», sin tocar los datos: lo que el tablero filtra u ordena sigue igual.
   Reglas: solo un texto que es entero «N° - Nombre» (2 a 6 cifras, el nombre empieza con letra); nada dentro de un
   campo, un gráfico (svg, canvas), un script o algo marcado data-sin-ficha. En un <option>, el value queda fijo y
   la ficha se ve en la lista del menú si el navegador la dibuja (Chrome y Edge 135+); si no, «289 Piping hidrógeno». */
(function () {
  'use strict';
  var raiz = document.documentElement;
  if (!raiz || !raiz.hasAttribute('data-fichas') || window.__quempinFichas) return;
  window.__quempinFichas = true;
  var PATRON = /^(\s*)(\d{2,6}) - (\S.*?)(\s*)$/;
  var LETRA = /^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ¿¡"«(]/;
  var SALTAR = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, INPUT: 1, SELECT: 0, svg: 1, SVG: 1, CANVAS: 1, TITLE: 1, NOSCRIPT: 1, CODE: 1, PRE: 1 };

  var css = document.createElement('style');
  css.textContent =
    ':where(.n-ficha){display:inline-flex;align-items:center;justify-content:center;min-width:34px;height:19px;padding:0 6px;' +
    'margin-right:6px;vertical-align:1px;border-radius:999px;background:#fff2eb;border:1px solid #f3c2a8;color:#b23a00;' +
    'font-size:0.85em;font-weight:900;line-height:1;font-variant-numeric:tabular-nums;white-space:nowrap;box-sizing:border-box}' +
    ':where(:root[data-theme="dark"] .n-ficha){background:#3a2417;border-color:#6b3a1f;color:#ff8a4d}' +
    '@media (prefers-color-scheme: dark){:where(:root:not([data-theme="light"]) .n-ficha){background:#3a2417;border-color:#6b3a1f;color:#ff8a4d}}' +
    ':where(.n-ficha-sep){font-size:0}:where(option .n-ficha-sep){display:none}';
  (document.head || raiz).appendChild(css);

  function saltar(el) {
    for (var e = el; e && e !== raiz; e = e.parentNode) {
      if (e.nodeType !== 1) continue;
      if (SALTAR[e.nodeName] === 1 || e.namespaceURI === 'http://www.w3.org/2000/svg') return true;
      if (e.isContentEditable || (e.hasAttribute && e.hasAttribute('data-sin-ficha'))) return true;
      if (e.classList && e.classList.contains('n-ficha')) return true;
    }
    return false;
  }
  function ficha(n) {
    var s = document.createElement('span');
    s.className = 'n-ficha';
    s.textContent = n;
    s.title = 'N° ' + n;
    return s;
  }
  // Un nodo de texto «289 - Nombre» → [ficha 289][« »][Nombre]. El espacio queda en el texto (la copia y el
  // textContent dicen «289 Nombre») pero no se ve: la ficha ya separa.
  function convertirTexto(nodo) {
    var m = PATRON.exec(nodo.nodeValue);
    if (!m || !LETRA.test(m[3])) return;
    var p = nodo.parentNode;
    if (!p || saltar(p)) return;
    if (p.nodeName === 'OPTION' && !p.hasAttribute('value')) p.setAttribute('value', p.textContent);
    var frag = document.createDocumentFragment();
    if (m[1]) frag.appendChild(document.createTextNode(m[1]));
    frag.appendChild(ficha(m[2]));
    var sep = document.createElement('span');
    sep.className = 'n-ficha-sep';
    sep.textContent = ' ';
    frag.appendChild(sep);
    frag.appendChild(document.createTextNode(m[3] + m[4]));
    p.replaceChild(frag, nodo);
  }
  function recorrer(desde) {
    if (desde.nodeType === 3) { convertirTexto(desde); return; }
    if (desde.nodeType !== 1 && desde.nodeType !== 11) return;
    if (desde.nodeType === 1 && saltar(desde)) return;
    var w = document.createTreeWalker(desde, NodeFilter.SHOW_TEXT, null);
    var lista = [];
    for (var n = w.nextNode(); n; n = w.nextNode()) if (/\d - /.test(n.nodeValue)) lista.push(n);
    lista.forEach(convertirTexto);
  }
  var pendientes = [];
  var programado = false;
  function procesar() {
    programado = false;
    var l = pendientes;
    pendientes = [];
    l.forEach(function (n) { if (n.isConnected) recorrer(n); });
  }
  function encolar(n) {
    pendientes.push(n);
    if (!programado) { programado = true; (window.queueMicrotask || setTimeout)(procesar); }
  }
  function empezar() {
    recorrer(document.body);
    new MutationObserver(function (cambios) {
      cambios.forEach(function (c) {
        if (c.type === 'characterData') encolar(c.target);
        else for (var i = 0; i < c.addedNodes.length; i++) encolar(c.addedNodes[i]);
      });
    }).observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  if (document.body) empezar();
  else document.addEventListener('DOMContentLoaded', empezar);
  window.QuempinFichas = { recorrer: recorrer, ficha: ficha };
})();
