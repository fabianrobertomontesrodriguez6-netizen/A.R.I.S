# Informe 06 — ARIS portátil: todo dentro de su carpeta

**Fecha:** 2 de diciembre de 2026, 13:40
**Lo que pediste:** que todo lo que ARIS necesita esté dentro de su carpeta, para usarla en otro PC sin instalar nada
(con el mal internet de Cuba), que no se rompa si cambias el disco o el nombre de la unidad, y que los proyectos los
busque en la misma unidad donde está ARIS.
**Tus decisiones:** contraseñas del correo y del calendario **dentro** de ARIS; quieres también **Windows**; las copias
viejas de este PC se **guardan** hasta que pruebes.
**Estado al terminar:** hecho y probado en Linux. ARIS arranca y funciona desde el disco sin usar nada de fuera.
Windows queda para otro trabajo (abajo explico por qué).

---

## 1. Qué hay ahora dentro de A.R.I.S

| Carpeta | Qué es | Antes estaba en |
|---|---|---|
| `sistema/linux-x64/python` | Python 3.13 portátil con todas sus librerías (núcleo, voz, oído, libros, sentido) | `/usr/bin/python3` + `~/.local/share/aris/venv` |
| `sistema/linux-x64/python-voz` | Python 3.11 portátil con la voz clonada (Chatterbox, PyTorch) | `~/.local/share/uv` + `~/.local/share/aris/shorts/voz-venv` |
| `sistema/linux-x64/node` | Node.js 22 portátil (Remotion, para montar los videos) | `/usr/bin/node` |
| `SHORTS/node_modules` | Remotion y su navegador para renderizar | enlace a `~/.local/share/aris/shorts` |
| `datos/usuario` | Su memoria (`aris.db`), registros, correo y calendario | `~/.local/share/aris` |
| `datos/modelos` | Voces (Piper), oído (Vosk), sentido | `~/.local/share/aris/modelos` |
| `datos/huggingface` | El modelo de tu voz clonada | `~/.cache/huggingface` |
| `Biblioteca` | Tus libros | `~/ARIS-Biblioteca` |

Python y Node portátiles son las versiones oficiales hechas para funcionar en casi cualquier Linux de 64 bits
(de los últimos ~8 años), sin instalar nada. La ventana (`ARIS`) ya lo era. En total, unos 7 GB más en el disco.

## 2. Que no se rompa si cambia el disco, el nombre o el PC

- **Nada de rutas fijas en el código.** Todo se calcula desde donde esté la carpeta de ARIS.
- **Las rutas que ARIS había guardado se arreglan solas** al arrancar (`config.reubicar`). Si guardó
  `/media/rocko/NAILY/PROYECTOS` y el disco ahora es `/media/ana/DISCO`, busca el mismo final dentro de su unidad y
  encuentra `/media/ana/DISCO/PROYECTOS`. Lo mismo con los libros (sin volver a leerlos ni perder sus vectores),
  la carpeta de trabajo y el último guion. Funciona también con rutas de Windows (`E:\PROYECTOS\…`).
- **Proyectos en la misma unidad:** si no le has dicho dónde están, busca `PROYECTOS` en la raíz del disco donde
  está ARIS. Si le dices una carpeta de otro disco, te avisa de que no viajará con ella.
- **De paso, se arregló sola tu carpeta de proyectos:** ARIS tenía guardada `MAMA-FABIAN/PROYECTOS`, que ya no
  existe porque la moviste a la raíz del disco. Ahora apunta a `/media/rocko/NAILY/PROYECTOS`.
- **`crear-acceso.sh`:** al llegar a otro PC (o si cambias el nombre del disco), ejecútalo una vez y deja ARIS en
  el menú y en el escritorio apuntando a donde esté. El acceso del menú de este PC apuntaba a una ruta vieja
  que ya no existía; lo he arreglado así.
- Si otro PC monta el disco sin permiso de ejecutar programas, `./aris-consola` arranca Python igual.

## 3. Cómo lo probé

- **Desde el disco, sin nada de fuera:** Python carga todas sus librerías (15 s en frío), Node y Remotion
  responden, y la voz clonada carga PyTorch y Chatterbox (2 min 15 s en frío desde el USB). Ningún enlace
  apunta ya fuera de la carpeta.
- **ARIS de verdad, abierta desde el disco:** arranca en 27 s, con el núcleo y el oído usando el Python portátil.
  Le hablé: recordó tu nombre y el trato («Señor»), sus 36 libros, el correo (52 sin leer, con las credenciales
  nuevas), la agenda y el proyecto CoopLANDsII en la carpeta que se arregló sola.
- **Base de datos:** comprobé que estaba sana antes y después de copiarla (`integrity_check` correcto, 410 episodios).
- **Pruebas automáticas:** 179 al terminar esta parte (8 nuevas de portabilidad: disco renombrado, ruta de Windows,
  libros movidos sin releer, copia vieja que sigue existiendo, proyectos fuera del disco, ajustes al arrancar).

## 4. Errores míos (arreglados)

- **Libros duplicados:** como tus libros viejos siguen en `~/ARIS-Biblioteca`, la primera vez ARIS vio 63 libros
  (los viejos y los nuevos). Ahora, si un libro existe dentro de su carpeta, usa esa copia y quita el duplicado
  conservando la ficha original y sus 17.919 vectores. Volvió a 36.
- Al editar `biblioteca.py` me comí el comienzo de una función; lo cazaron las pruebas.
- Al crear el Python portátil, `uv` dejó un enlace sobrante en `~/.local/bin/python3.13`. Lo borré.
- Sobrescribí tu acceso del escritorio y perdí su nombre «A.R.I.S» y su ajuste de KDE para la barra de tareas.
  Los recuperé.

## 5. Lo que hay que saber

- **SQLite en el disco USB:** cada guardado cuesta ~0,1 s. Lo puse en modo `synchronous=NORMAL`: si se va la luz
  no se corrompe, como mucho pierde lo último que estaba guardando.
- **Contraseñas en el disco:** como elegiste, van en `datos/usuario`. NTFS no tiene permisos: si pierdes el disco,
  revoca la contraseña de aplicación en https://myaccount.google.com/apppasswords.
- **Arranca más lento** que con todo en el disco interno (27 s, y la primera pregunta a los libros puede tardar
  ~18 s mientras carga). Es el precio de un disco USB con NTFS.
- **En otro PC Linux** necesita lo que trae cualquier escritorio: sonido, `xdg-open`, notificaciones… Eso no se
  puede llevar dentro.

## 6. Windows: por qué queda aparte

No es copiar: ARIS usa piezas que en Windows no existen o funcionan distinto (el canal entre ventana y núcleo, abrir
programas, volumen, brillo, capturas, notificaciones, el micrófono), y habría que bajar otra versión de Python, Node
y todas las librerías para Windows (~3 GB con la voz clonada). La carpeta ya está preparada para tenerla al lado
(`sistema/win-x64/`), y la búsqueda de rutas ya entiende rutas de Windows. Dime cuándo quieres hacerlo.

## 7. Qué cambió de verdad en tu equipo

- **Copié** (no moví) todo a la carpeta de ARIS: unos 7 GB más en NAILY. Las copias viejas siguen en este PC hasta
  que me digas «bórralas»: `~/.local/share/aris` (con las 3 copias de la base), `~/.cache/huggingface` (3 GB),
  `~/.local/share/uv`, `~/ARIS-Biblioteca`. Liberarías unos 7 GB de `/home`.
- Quité de `SHORTS` tres enlaces que apuntaban fuera (`node_modules`, `.venv-tools`, `voz/.venv`); `node_modules`
  ahora es una carpeta de verdad dentro.
- Accesos de ARIS en el menú y el escritorio: rehechos apuntando a `/media/rocko/NAILY/A.R.I.S`.
- `.venv-tools` (numpy, scipy, uv) no lo copié: ARIS no lo usa.

## 8. Archivos tocados

`core/aris/config.py` (rutas portátiles, `UNIDAD`, `reubicar`), `core/aris/nucleo.py`, `core/aris/biblioteca.py`,
`core/aris/memoria.py`, `core/aris/correo.py`, `core/aris/sentido.py`, `core/aris/videos.py`,
`core/aris/habilidades/proyectos.py`, `ui/Motor.cs` (y el binario `ARIS`, recompilado), `aris-consola`,
`instalar.sh`, `crear-acceso.sh` (nuevo), `SHORTS/package.json`, `core/tests/test_portatil.py` (nuevo), `CLAUDE.md`.
