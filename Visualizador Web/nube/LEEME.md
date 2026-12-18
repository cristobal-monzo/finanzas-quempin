# Portal QUEMPIN en Cloudflare (nube)

Migración en paralelo del Portal. El equipo sigue en GitHub Pages; esto lo ve solo el
usuario hasta el cambio. Plan completo: `Documentación/Planes y análisis/2026-12-18-migracion-cloudflare-en-paralelo.md`
(en la carpeta Proyectos Claude).

## Estado

| Etapa | Estado |
|---|---|
| 0. Worker cerrado con Access, solo el usuario | En línea 2026-12-18 (Access: All traffic, regla «Cloudflare account») |
| 1. Mismo sitio: cada ruta se trae de GitHub Pages tal cual | En línea 2026-12-18; falta la dirección de vuelta en Entra (abajo) |
| 2. Espejo de datos (paso `nube` del procesador + D1) | Pendiente |

Dirección: <https://portal-quempin.panol-quempin.workers.dev> (`/` lleva a `/finanzas-quempin/portal/`).

## Etapa 1: cómo funciona

`src/worker.js` (`desdeGitHub`) trae `https://cristobal-monzo.github.io<ruta>` con la misma ruta, así el Portal, los
tableros, el Formulador y la Calculadora quedan en un solo origen y los marcos y el `localStorage` funcionan como en
GitHub. No se publica nada dos veces: lo que se publica en GitHub aparece aquí al instante. A GitHub solo le llegan
`Accept`, `Accept-Language`, `If-None-Match`, `If-Modified-Since`, `Range` y `User-Agent` (nunca la cookie ni el JWT de
Access); vuelve sin `Set-Cookie` y con `Cache-Control: private, no-cache`. Una redirección de GitHub vuelve relativa.

**Microsoft 365**: el Portal pide entrar con la cuenta (`cuenta.js`), que vuelve a
`<origen>/finanzas-quempin/portal/`. Esa dirección tiene que estar en la app «Portal QUEMPIN» de Entra, plataforma
**Single-page application** (la misma lista donde están las de github.io), o Microsoft responde «redirect_uri no
coincide»:

    https://portal-quempin.panol-quempin.workers.dev/finanzas-quempin/portal/
    https://portal-quempin.panol-quempin.workers.dev/formulacion-proyectos-quempin/

## Cómo está cerrado

El Worker **no muestra nada** si el pedido no trae el JWT de Cloudflare Access firmado por el
equipo (`TEAM_DOMAIN`) para esta aplicación (`POLICY_AUD`). Sin esos dos secretos responde 403
a todo. Dos candados: Access en el borde y la revisión del JWT en el código
(`src/worker.js`, `validarAccess`).

## Pasos del usuario: cerrar el acceso (una vez, ~5 min)

1. Entra a <https://dash.cloudflare.com> con tu cuenta (la misma del Pañol).
2. **Workers & Pages → `portal-quempin` → Settings → Domains & Routes**.
3. En la fila **workers.dev**, botón **Enable Cloudflare Access**. Si pide crear Zero Trust
   o un nombre de equipo, elige el plan **Free** (hasta 50 usuarios; puede pedir una tarjeta
   aunque cobre $0) y un nombre de equipo, por ejemplo `quempin`.
4. En **Manage Cloudflare Access**, deja **solo tu correo** (`…@quempin.cl`).
5. La ventana muestra dos datos: el **AUD tag** y el **team domain**. Cópialos y pásaselos a
   Claude, o cárgalos tú desde esta carpeta:

   ```
   npx wrangler secret put TEAM_DOMAIN     # ej. quempin.cloudflareaccess.com
   npx wrangler secret put POLICY_AUD      # el AUD tag
   ```

   No son contraseñas, pero no van en git.
6. Abre `https://portal-quempin.<tu-subdominio>.workers.dev`: pide tu correo, llega un código,
   y la página dice «Entraste como …». En una ventana privada sin entrar: debe pedir el código.

## Probar y publicar

```
npm install          # una vez
npm run pruebas      # node --test; también corre en pytest (tests/test_nube_worker.py)
npm run publicar     # pruebas + wrangler deploy
```

## Lo que vive solo en el navegador (inventario 2026-12-18, para la etapa 5)

El `localStorage` y el IndexedDB son por origen: en la dirección nueva parten vacíos. Lo que
hay que llevar con la página «Llevar mis datos»:

- **Formulador: los proyectos** (`qpn.formulacion.proyectos.v1`, `…config.v1`, `…oferta.v1`,
  `…compartida.v1`, `…iniciales`, `quempin_fp_*`). Los proyectos viven en el navegador de cada
  persona: **es lo más delicado**.
- Portal: lo pendiente de guardar (`quempin_portal_*_pendiente`), `quempin_portal_dispositivo`,
  pestañas, menú, conexiones, `quempin_portal_graph`.
- Comunes: `quempin_usuario`, `quempin_viz_clave` (la clave del candado), `quempin_cuenta*`, temas.
- IndexedDB: `qpn-intercambio` (carpeta conectada: se conecta otra vez), `qpn-graph` (caché),
  `qpn-rendiciones` (borradores de rendiciones: hay que llevarlos).
