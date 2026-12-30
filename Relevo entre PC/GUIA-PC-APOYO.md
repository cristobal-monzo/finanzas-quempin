# Guía: preparar el PC de apoyo

Con esto, un segundo computador puede actualizar todo el Portal con un doble clic, aunque el PC principal esté apagado.
Se hace una sola vez.

## Antes de empezar

La persona que administra el sistema debe:

- haber activado el relevo en el PC principal (`LEEME.md`, sección «Activar»);
- entregarte, por un medio privado, tres datos: la **clave del turno de apoyo**, la **contraseña de la Planilla** y la
  **contraseña de los tableros**;
- haber dado a tu cuenta de GitHub permiso para escribir en el repositorio `finanzas-quempin`.

No envíes esas claves por un grupo ni las guardes en OneDrive.

## 1. Sincroniza las carpetas

En SharePoint, con tu cuenta de QUEMPIN, abre cada una y presiona **Sincronizar**:

| Carpeta | Para qué |
|---|---|
| Formulación de proyectos | Planilla de Ingreso y datos del Portal |
| Centro de Costos (la que tiene «Facturas y Boletas») | Facturas y paquetes entre los PC |
| Análisis Financiero (la que tiene «Análisis de Proyectos 2026.xlsx») | Libro de Análisis Financiero |

En el Explorador, clic derecho en cada una y **Mantener siempre en este dispositivo**. Tu cuenta debe poder **editar**
en las tres: crea un archivo de prueba y bórralo.

## 2. Instala los programas

Excel de escritorio debe estar instalado y con sesión iniciada. Después, en PowerShell:

```
winget install Git.Git
winget install GitHub.cli
winget install Python.Python.3.14
winget install OpenJS.NodeJS.LTS
npm install -g @anthropic-ai/claude-code
```

Cierra PowerShell y ábrelo de nuevo. Luego inicia sesión en GitHub y en Claude:

```
gh auth login
gh auth setup-git
git config --global user.name "PC de apoyo"
git config --global user.email "TU-USUARIO@users.noreply.github.com"
claude
```

En `git config`, pon tu usuario de GitHub. Cuando Claude termine de iniciar sesión, escribe `/exit`.

## 3. Baja el sistema

Va en `C:\QUEMPIN`, **nunca dentro de OneDrive**:

```
mkdir C:\QUEMPIN
cd C:\QUEMPIN
git clone https://github.com/cristobal-monzo/finanzas-quempin.git "Finanzas QUEMPIN"
cd "Finanzas QUEMPIN"
git worktree add .worktrees/gh-pages gh-pages
py -3.14 -m pip install -r requirements.lock
py -3.14 -m playwright install chromium
cd "Relevo entre PC"
```

## 4. Une las carpetas y carga las claves

```
py -3.14 instalar.py
py -3.14 instalar.py claves
```

El primero encuentra las carpetas del paso 1 y crea el acceso directo **Actualizar todo QUEMPIN** en el escritorio. Si no
encuentra una, dice cómo indicársela. El segundo pide las tres claves y termina con una lista: todo debe decir `[OK]`.

## 5. Prueba sin escribir nada

```
py -3.14 actualizar_todo.py --prueba
```

Si termina sin `[FALTA]` ni errores, el PC está listo.

## Uso de cada día

1. Revisa que OneDrive diga **Actualizado**. Cierra los libros de Excel.
2. Doble clic en **Actualizar todo QUEMPIN**.
3. Espera el resumen final. «LISTO» es correcto; «REVISAR» trae el detalle más arriba.
4. No apagues el PC hasta que OneDrive vuelva a decir **Actualizado**: así tus cambios llegan al principal.

## Si aparece un mensaje

| Mensaje | Qué hacer |
|---|---|
| El PC principal está actualizando | Nada: espera solo, hasta 20 minutos |
| OneDrive todavía no baja… | Espera a que OneDrive termine y vuelve a intentar |
| Cierra «…»: está abierto en este PC | Cierra ese Excel y vuelve a intentar |
| Los dos PC cambiaron: … | No se perdió nada. Avisa a la persona que administra: ella decide qué versión queda |
| Tiene cambios sin guardar | Alguien modificó el código en este PC. Avisa a la persona que administra |

## Lo que este PC no hace

Sigue a cargo del principal: mandar correos (rendiciones y alertas), mover y crear carpetas de proyectos, y consultar
Mercado Público, el Pañol, la app de terreno y Sistema QUEMPIN.
