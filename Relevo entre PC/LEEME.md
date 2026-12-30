# Relevo entre PC

Dos computadores pueden actualizar el Portal, nunca a la vez. El principal sigue con sus tareas programadas; el de apoyo
lo hace a mano. **Sin `%LOCALAPPDATA%\QUEMPIN\equipo.json`, nada de esto actúa** y todo corre como antes.

| Archivo | Qué es |
|---|---|
| `relevo.py` | El turno y el paquete (el porqué está en su encabezado) |
| `actualizar_todo.py`, `Actualizar todo.cmd` | La orden del PC de apoyo |
| `instalar.py` | Prepara y revisa el PC de apoyo |
| `GUIA-PC-APOYO.md` | La guía para quien usa ese PC |
| `nube/` | El Worker `quempin-turno` y su base D1 |

## Cómo funciona

1. Antes de escribir, el PC pide el **turno** a Cloudflare. Si lo tiene el otro, espera o se salta la vuelta. Se renueva
   cada 4 minutos y vence a los 15 si el PC se apaga.
2. Con el turno, compara el número del último **paquete** con el suyo. Si es otro, espera a que OneDrive lo baje (por su
   huella) y lo aplica, con respaldo en `%LOCALAPPDATA%\QUEMPIN\relevo-respaldos`.
3. Revisa que OneDrive ya bajó lo compartido que no va en el paquete: Análisis Financiero, Planilla, Intercambio, y que
   en el buzón no quede nada que el otro ya atendió.
4. Trabaja. Al terminar, si cambió algún libro, deja un paquete nuevo y suelta el turno.

Toman el turno: `procesar.py`, `planilla_escritura.py` y los `driver.py` de Actualizar_Finanzas, Centro de Costos y
Análisis Financiero. Un programa nuevo que escriba datos debe usar `relevo.con_turno(...)`; un archivo nuevo que viva solo
en el disco del principal va en `CONJUNTOS`.

**Sin internet**, el principal sigue solo; el de apoyo no trabaja.

## Activar

Hazlo con el PC principal encendido. Cada paso se puede deshacer.

1. **El turno en Cloudflare**, desde `nube/`:
   ```
   npx wrangler d1 create quempin-turno
   ```
   Copia el `database_id` en `wrangler.toml` y guárdalo en git. Después:
   ```
   npx wrangler d1 execute quempin-turno --remote --file=schema.sql
   npx wrangler deploy
   npx wrangler secret put CLAVE_PRINCIPAL
   npx wrangler secret put CLAVE_APOYO
   npx wrangler secret put CLAVE_PAQUETE
   ```
   CLAVE_PAQUETE cifra los paquetes, porque todo el equipo entra a esa carpeta; ningún PC la guarda:
   `py -3.14 -c "import secrets; print(secrets.token_hex(32))"`. Las otras dos, distintas entre sí: `py -3.14 -c "import secrets; print(secrets.token_urlsafe(48))"`.
2. **El principal**: `py -3.14 relevo.py configurar principal`. En unos 5 minutos, `py -3.14 relevo.py estado` debe
   mostrar el paquete 1.
3. **El PC de apoyo**: `GUIA-PC-APOYO.md`.
4. **La prueba**: las comprobaciones del plan, en ese orden.

## Desactivar

- En el principal, `py -3.14 relevo.py desactivar`: vuelve a trabajar solo. No uses el de apoyo mientras tanto.
- Para dejar fuera al PC de apoyo: `npx wrangler secret delete CLAVE_APOYO` (desde `nube/`), quita su permiso en GitHub y
  cambia la contraseña de los tableros (`Visualizador Web/cambiar_contrasena.py`).

## Un conflicto

Aparece si los dos PC cambiaron el mismo libro (por ejemplo, alguien editó el Excel del principal mientras el de apoyo
trabajaba). Queda en `logs/relevo_AAAA-MM.log` y ese PC deja de actualizar hasta que alguien decida:

- `py -3.14 relevo.py resolver mio`: queda lo de este PC.
- `py -3.14 relevo.py resolver paquete`: queda lo del otro. Lo de este PC va al respaldo.

Antes de decidir, compara los dos libros: `py -3.14 relevo.py extraer` deja los del otro PC en
`%LOCALAPPDATA%\QUEMPIN\relevo-extraido`. Borra esa carpeta al terminar.
