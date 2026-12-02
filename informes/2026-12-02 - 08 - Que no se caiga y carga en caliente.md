# Informe 08 — Que ARIS no se caiga y se actualice sin cerrarse

**2 de diciembre de 2026, 16:20–16:55**

## Qué pidió Fabián

Que ARIS entrene para ser mejor y no se caiga tanto. Que se actualice en caliente: dejarla abierta y que lo nuevo
se cargue sin cerrar la ventana. Después pidió además: probar solo hablando con la ARIS abierta, trabajar con un repo
git y ramas, no dejar archivos basura, y que ARIS se nutra buscando en internet por su cuenta (sin tocar su Firefox)
y con más libros.

## Por qué se caía (lo que encontré)

1. **El núcleo tardaba 47 s en arrancar y la ventana solo esperaba 20 s.** Cada arranque reentrenaba la red de
   intenciones (24 307 frases), porque sus datos cambian a medida que aprende. La ventana se rendía con «el núcleo no
   respondió a tiempo».
2. **Falta de memoria en el PC.** Hoy el sistema mató procesos por falta de RAM a las 15:42, 15:54 y 16:24
   (7,8 GB, **sin swap**; Firefox llegó a 3 GB). ARIS no puede evitar eso, pero ahora se recupera sola.
3. **Si el núcleo moría, la ventana se quedaba muerta**: no se reconectaba ni lo volvía a lanzar.
4. **Una fuga pequeña de memoria:** cada reentreno dejaba la red anterior en memoria para siempre.

## Qué hice

- **Arranque sin esperar** (`cerebro.py`, `nucleo.py`): ARIS arranca con la red guardada aunque sea de datos
  anteriores y se reentrena en segundo plano; al terminar cambia la red en caliente. Igual con el etiquetador.
- **Carga en caliente del código** (`recarga.py`, nuevo; `servidor.py`, `__main__.py`): el núcleo vigila sus `.py`.
  Cuando cambian, espera a que el código lleve 6 s quieto y a que ARIS esté libre (sin orden ni tarea en marcha, sin
  entrenar, sin video, y 20 s sin que le hables). Comprueba en otro proceso que el código nuevo importa bien —si tiene
  un error no se reinicia y lo apunta en el registro— y se sustituye a sí mismo (mismo proceso, código nuevo).
- **La ventana no se cierra nunca** (`ui/Motor.cs`, `ui/Ventana.cs`): si pierde el núcleo dice «Actualizándome… vuelvo
  en unos segundos» y se reconecta. Si el núcleo murió lo vuelve a lanzar (con espera creciente si cae varias veces
  seguidas); si está vivo pero colgado 4 minutos, lo reinicia; también relanza el oído. Espera hasta 3 minutos al
  arrancar. Al relanzar, el registro se añade (antes se borraba y se perdía la causa de la caída).
- **El socket se repara solo**: si desaparece o lo pisa otro proceso, el núcleo lo vuelve a crear.
- **Sin fuga**: en la ARIS de verdad solo se guarda en memoria la última red de cada tipo.
- **Repo git** en la carpeta de ARIS: `main` y la rama `carga-en-caliente` (fusionada). Fuera del repo: `datos/`,
  `sistema/`, `Biblioteca/`, binarios y `node_modules` (lo grande y lo personal).

## Cómo lo medí (números honestos)

- Arranque del núcleo: **47 s → 8 s** (con la red al día; si tiene que reentrenar, responde igual en segundos y
  reentrena detrás).
- Recarga en caliente con la ventana de Fabián abierta: tres veces hoy. Las dos últimas (16:44:55 y 16:45:50) volvieron
  en **9 y 10 s**, mismo proceso, ventana reconectada sola.
- Caída simulada (núcleo terminado a la fuerza a las 16:42:25): la ventana lo relanzó y respondía a las 16:42:32.
- Pruebas automáticas: **197 → 207**, todas bien (nuevas: arranque con red vieja, cambio en caliente, vigía de código,
  código roto que no recarga, singular).

## Entrenar y nutrirla (todo pedido a ARIS hablándole)

- «entrénate»: red nueva aceptada, **87/90** en el examen fijo (igual que antes; solo tenía 1 corrección nueva).
- Tarea 0 del plan (preguntas sobre una orden): ya funcionaba; marcada.
- **Tarea 2, plurales en «qué es»**: «qué son las tuplas» daba «Tuplas: Los elementos de una tupla…» (un título de
  glosario). Ahora, si el singular tiene una frase que lo define, usa el singular: «Una tupla es un conjunto de tamaño
  fijo de valores…»; «qué son las listas» → «Una lista es una secuencia». Regla general del plural, sin copiar frases.
- «importa las guías de programación»: 27 guías (eran las que ya tenía; se actualizaron).
- «documéntate sobre…» (su propio buscador, no el navegador de Fabián): Symfony, MySQL, Xdebug, ssh-agent y OpenVPN,
  bien y guardados en su biblioteca. **Fallaron** «docker compose» (trajo «Virtualización a nivel de sistema
  operativo») y «composer de php» (trajo PHP): apuntado como tarea 15 del plan.

## Errores míos

- Lancé un núcleo de prueba aparte; coincidió con que Fabián reabrió la ventana y hubo dos núcleos peleando por el
  socket. Lo paré. De ahí salieron dos arreglos (socket que se repara solo, núcleo colgado que se reinicia), pero no
  debí hacerlo: Fabián pidió probar solo con la ARIS abierta.
- La primera recarga real se quedó colgada: cerrar el servidor esperaba a que la ventana se fuera y la ventana esperaba
  al núcleo. Arreglado (el núcleo cierra las conexiones él mismo); tuve que terminar ese núcleo y la ventana lo relanzó.
- La comprobación del código nuevo no encontraba el paquete sin `PYTHONPATH`; lo vio una prueba y está arreglado.
- Primer intento del plural: no bastó (tomaba «las tuplas además son…» por definición); corregido en el segundo.
- Dejé archivos de prueba fuera de ARIS; borrados.

## Qué queda

- **RAM del PC**: sin swap, cualquier pico (Firefox) mata procesos. Recomendable crear swap o zram (necesita sudo).
- Tarea 15 (temas de dos palabras al documentarse) y el resto del plan (1, 3–6, 11–14).
- Libros nuevos de verdad: ARIS no tiene una orden para descargar libros libres; sería una skill nueva y necesita el
  «sí» de Fabián.
- Cambios en la ventana (`ui/`) siguen necesitando reabrirla una vez.

## Archivos tocados

`core/aris/recarga.py` (nuevo), `core/aris/servidor.py`, `core/aris/__main__.py`, `core/aris/cerebro.py`,
`core/aris/nucleo.py`, `core/aris/habilidades/libros.py`, `core/tests/test_recarga.py` (nuevo),
`core/tests/test_singular.py` (nuevo), `ui/Motor.cs`, `ui/Ventana.cs`, binario `ARIS`, `.gitignore` (nuevo),
`CLAUDE.md`, `informes/estudio/plan.md`.
