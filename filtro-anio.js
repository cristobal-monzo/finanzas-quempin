/* filtro-anio.js — El año elegido en la cabecera del Portal, dentro de cada herramienta (2026-12-30, pedido del usuario:
   «al aplicar el filtro de 2026 o 2025, que se genere un filtro en cada una de las herramientas; en el Centro de Costos o el
   Análisis Financiero, que solo aparezcan los proyectos y costos del año seleccionado»).
   Una sola copia: candado.incrustar() la mete en cada tablero junto a fichas.js, el Portal la enlaza (../filtro-anio.js) y
   el Formulador lleva una copia idéntica en js/ (tests/test_filtro_anio.py).
   - Aquí vive la regla de lo elegido (quempin_portal_anios): vale para el año en que se eligió; en un año nuevo, el año en
     curso. El Portal la lee con la misma función (leer) y avisa los cambios con cambiar().
   - Solo filtra dentro del Portal, donde el selector está a la vista. Un tablero abierto aparte muestra todo.
   - Cada herramienta dice qué año tiene cada cosa y pinta la línea de lo que queda fuera con nota(). */
(function (global) {
  'use strict';
  if (global.QuempinAnio) return;
  var CLAVE = 'quempin_portal_anios';
  var CORRELATIVO = 2027;    // desde este año el N° lleva el año: 27001 → 2027 (planilla_escritura.py)
  var SIN_FECHA = 2026;      // lo que no trae ninguna fecha es de antes del selector

  function leer() {
    var hoy = new Date().getFullYear(), g = null;
    try { g = JSON.parse(localStorage.getItem(CLAVE) || 'null'); } catch (e) { g = null; }
    if (!g || g.hecho !== hoy || !Array.isArray(g.anios)) return [hoy];
    return g.anios.filter(function (a) { return Number.isInteger(a) && a > 2000 && a < 2100; });
  }
  // La ventana del Portal que tiene a esta herramienta dentro, o null
  function portal() {
    try {
      var p = global.parent;
      return p && p !== global && p.document.getElementById('btnAnio') ? p : null;
    } catch (e) { return null; }
  }
  // Lo que el Portal tiene a la vista ahora (anVista): otra ventana del Portal pudo guardar después otro año
  function inicial() {
    var p = portal();
    if (!p) return [];
    return typeof p.anVista === 'function' ? Array.prototype.slice.call(p.anVista()) : leer();
  }
  var elegidos = inicial();      // [] = todos los años
  var avisar = null;

  function vale(anio) { return !elegidos.length || elegidos.indexOf(anio) !== -1; }
  // El año de una fecha «2026-12-18», «2026-12» o «18-12-2026»; null si no se entiende
  function deFecha(v) {
    var m = /^(20\d\d)-\d\d/.exec(String(v || '')) || /^\d\d-\d\d-(20\d\d)/.exec(String(v || ''));
    return m ? Number(m[1]) : null;
  }
  // El año de un N° por año (27001 → 2027); null si es un N° seguido de antes (3–357)
  function deN(v) {
    var n = Number(v), a = 2000 + Math.floor(n / 1000);
    return Number.isInteger(n) && n > 9999 && n < 100000 && a >= CORRELATIVO ? a : null;
  }

  /* Los elementos del año elegido. anioDe(x): su año, o null si no tiene fecha. Lo que queda fuera se junta para nota(). */
  function filtrar(lista, anioDe) {
    var fuera = {}, n = 0;
    var dentro = lista.filter(function (x) {
      var a = anioDe(x) || SIN_FECHA;
      if (vale(a)) return true;
      fuera[a] = (fuera[a] || 0) + 1;
      n++;
      return false;
    });
    return { dentro: dentro, fuera: fuera, n: n };
  }

  function verTambien(anios) {
    var p = portal();
    if (p && typeof p.anElegir === 'function') p.anElegir(anios);
  }
  /* «48 documentos de 2025 no se ven por el año elegido. Ver también 2025». `antes`: el elemento sobre el que va la línea
     (sin él, después de la cabecera del tablero). Se vuelve a llamar en cada cambio; sin nada fuera, la línea se quita. */
  function nota(fuera, uno, varios, antes) {
    var vieja = document.getElementById('quempinAnioNota');
    if (vieja) vieja.remove();
    var lista = Object.keys(fuera).map(Number).sort(function (a, b) { return b - a; });
    if (!lista.length) return null;
    var n = lista.reduce(function (s, a) { return s + fuera[a]; }, 0);
    var div = document.createElement('div');
    div.id = 'quempinAnioNota';
    if (!antes) div.className = 'viz-container';
    div.setAttribute('role', 'status');
    var p = document.createElement('p');
    p.style.cssText = 'margin:0 0 14px;font-size:13px;line-height:1.5;color:var(--text-secondary)';
    p.appendChild(document.createTextNode(lista.map(function (a, i) {
      return fuera[a].toLocaleString('es-CL') + (i ? '' : ' ' + (fuera[a] === 1 ? uno : varios)) + ' de ' + a;
    }).join(', ') + (n === 1 ? ' no se ve' : ' no se ven') + ' por el año elegido. '));
    var b = document.createElement('button');
    b.type = 'button';
    b.textContent = lista.length === 1 ? 'Ver también ' + lista[0] : 'Ver todos los años';
    b.style.cssText = 'font:inherit;font-weight:700;padding:4px 0;border:0;background:none;color:var(--brand-orange-ink,var(--text-primary));' +
      'text-decoration:underline;cursor:pointer';
    b.addEventListener('click', function () { verTambien(lista.length === 1 ? elegidos.concat(lista) : []); });
    p.appendChild(b);
    div.appendChild(p);
    if (antes) antes.parentNode.insertBefore(div, antes);
    else {
      var cab = document.querySelector('.viz-header');
      if (!cab) return null;
      cab.parentNode.insertBefore(div, cab.nextSibling);
    }
    return div;
  }

  /* El Portal cambió el año. La herramienta que sabe redibujarse lo dice con alCambiar(); las demás se vuelven a cargar en la
     misma pestaña interna (sus filtros van en el # y lo escrito sin enviar, en el navegador). */
  var PESTANA = 'quempin_anio_pestana';
  function cambiar(anios) {
    var nuevos = (anios || []).slice();
    if (nuevos.slice().sort().join() === elegidos.slice().sort().join()) return;
    elegidos = nuevos;
    if (avisar) { avisar(); return; }
    try {
      var t = document.querySelector('.viz-tab-btn[aria-selected="true"]');
      if (t) sessionStorage.setItem(PESTANA, location.pathname + '|' + t.getAttribute('data-tab'));
    } catch (e) { /* vuelve a la primera */ }
    location.reload();
  }
  // Después de cargar los datos: la pestaña interna en que estaba antes del cambio de año
  function volverAPestana() {
    try {
      var v = (sessionStorage.getItem(PESTANA) || '').split('|');
      sessionStorage.removeItem(PESTANA);
      if (v[0] !== location.pathname) return;
      var t = document.querySelector('.viz-tab-btn[data-tab="' + v[1] + '"]');
      if (t && !t.hidden) t.click();
    } catch (e) { /* queda en la primera */ }
  }

  global.QuempinAnio = {
    CLAVE: CLAVE, CORRELATIVO: CORRELATIVO, SIN_FECHA: SIN_FECHA,
    leer: leer, elegidos: function () { return elegidos.slice(); }, activo: function () { return elegidos.length > 0; },
    vale: vale, deFecha: deFecha, deN: deN, filtrar: filtrar, nota: nota, verTambien: verTambien,
    cambiar: cambiar, alCambiar: function (fn) { avisar = fn; }, volverAPestana: volverAPestana
  };
})(window);
