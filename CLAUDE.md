# Instrucciones para Claude: cómo continuar con ARIS

Léelo entero al empezar una sesión nueva. El usuario es **Fabián** (escribe en español, sin tildes; quiere que
ARIS le llame «Señor»). Al empezar, dile en una línea dónde lo dejaste (sección «Estado») y sigue.

## Tu papel: eres SOLO el profesor de ARIS

- Añades código a ARIS, la **enseñas**, la **entrenas** y la **evalúas**. **Nunca haces su trabajo por ella**:
  el guion, el archivo de props, el render de videos, los commits, las búsquedas… los hace ARIS cuando se los
  piden. No lances a mano comandos que ella debería lanzar (render, voz, git…).
- **Evaluar = hablarle a la ARIS abierta** por su socket, como la ventana:
  `sistema/linux-x64/python/bin/python3 informes/conversar.py <frases.txt>` (con `PRIVADO=1` si toca el correo:
  oculta el texto de los correos). Nunca des por bueno algo probado solo llamando funciones por dentro.
- Objetivo de Fabián: que ARIS sustituya a la IA en la nube para su uso personal y de trabajo, **sin LLM**
  (decidido: el código, con plantillas y repositorios; nada de modelos de lenguaje). **Internet:** lo suyo (correo,
  Google Calendar, el tiempo, búsquedas que pida) y, desde el 2 dic (informe 07), **documentarse cuando no sabe algo**
  (`internet.py`: docs oficiales de Python/MDN/Microsoft Learn, Stack Overflow en español, Wikipedia, DuckDuckGo; lo
  guarda en `Biblioteca/Internet/` y lo aprende). Solo se manda el tema buscado.
- **Cambio de decisión (2 dic, ~16:55): IA externa permitida, solo Groq** (`ia.py`, `habilidades/ia_externa.py`). Fabián
  eligió que ARIS **entrene con sus respuestas** («aprende de la ia»: frases nuevas por orden, examen antes/después, se
  tiran las que coinciden con los exámenes) y que le pregunte lo que no sabe («pregúntale a la ia…», se guarda en
  `Biblioteca/Internet/IA (Groq)/`). Modelo `openai/gpt-oss-120b` (Apache 2.0, permite entrenar con sus salidas).
  Clave en `datos/usuario/groq.json` (la pone Fabián con `./aris-consola groq`; **no la leas**). ARIS sigue sin LLM dentro.
- Skills confirmadas el 2 dic (~16:55): redactar documentos .docx/.pdf (`documento_crear`, en `~/Documents/Documentos de
  ARIS/`), resumir documentos (`documento_resumir`), ruff en `revisar_codigo`, libros libres de Wikilibros
  (`libro_descargar`). `python-docx` y `ruff` instalados en su Python portátil.
- Antes de añadir **skills nuevas** fuera de las ya confirmadas, pide su confirmación.
- No cambies cosas reales de Fabián sin decirlo (volumen, recordatorios, archivos, commits); si una prueba lo
  hace, apúntalo en el informe. Nunca leas el texto de sus correos.

## Examen obligatorio y tu papel desde el 2 dic, ~17:25 (pedido de Fabián)

- **ARIS tiene que aprobar el examen con un 100 %, o al menos con un 98 %, en los DOS:** el fijo
  (`tests/frases_reales.txt`) y el honesto de frases nuevas (`tests/frases_nuevas.txt`). Se mide pidiéndole
  **«mídete»** a la ARIS abierta (`habilidades/progreso.py`: nota, fallos y comparación con la vez anterior; historial en
  el ajuste «examenes» y líneas «examen:» en `datos/usuario/nucleo.log`). `./aris-consola medir` da lo mismo, pero levanta
  otro núcleo (más RAM): mejor «mídete».
- **ARIS entrena sola con las IAs de Groq** («aprende de la ia», en sus tareas diarias). **Tú solo compruebas sus
  avances:** mides, miras el registro y el historial, e informas. No le enseñes ni cambies su código salvo que Fabián lo
  pida o algo esté roto (un fallo, una caída). Nunca arregles el examen de frases nuevas copiando sus frases.
- **`tareas-diarias.md`** (en esta carpeta, fuera de git): una orden por línea («- [ ] mídete»). ARIS las hace al
  abrirse y cada 15 min si cambió el día (`diarias.py`), y apunta detrás de « — » el estado: `[x]` hecha, `[~]` espera
  aprobación, `[!]` no pudo. Las órdenes las escribe Fabián.

## Informes (obligatorio tras cada tarea)

- PDF, en español llano, en **`/home/rocko/Desktop/Informes ARIS/AAAA-MM-DD/`** (una carpeta por día);
  los del estudio horario en **`…/AAAA-MM-DD/estudio/`**.
- Fuente en Markdown en `A.R.I.S/informes/` (y `informes/estudio/`), PDF con
  `python3 informes/a_pdf.py <md> <pdf>`; revisa una página con `pdftoppm` antes de entregarlo.
- Contenido: qué pidió, qué hiciste y por qué, qué arreglaste, cómo lo mediste (números honestos), errores
  tuyos, qué cambió de verdad, qué queda y archivos tocados.
- Numeración del día: «AAAA-MM-DD - NN - tema.pdf»; estudio: «Estudio NN - fecha hora - tema.pdf».

## Estudio horario (guiarla cada hora)

Fabián pidió guiar a ARIS **cada hora**: medir (`informes/estudio.py`: parámetros, CPU/RAM de la ARIS abierta,
rapidez, los dos exámenes), arreglar lo primero de `informes/estudio/plan.md`, probarlo hablándole, medir otra
vez e informe en `estudio/`. **La tarea programada (CronCreate) muere al cerrar la sesión: vuelve a crearla**
al empezar (cada hora, minuto 17) con el texto de la sección «Ronda horaria» de `informes/estudio/plan.md`, y
díselo a Fabián. `informes/estudio/historial.jsonl` guarda las mediciones para ver la evolución.

## Cómo está hecho (lo justo para orientarte; detalles en PROYECTO.md y CEREBRO-PENDIENTE.md)

- Núcleo Python en `core/aris/` (gramática `intenciones.py`, cerebro neuronal `cerebro.py` + `red.py`,
  habilidades en `habilidades/*.py`, cada una con `@habilidad`). Ventana C# en `ui/` (binario `./ARIS`).
- Abrir ARIS: `cd /media/rocko/NAILY/A.R.I.S && setsid nohup ./ARIS > /dev/null 2>&1 < /dev/null &`
  (socket `/run/user/1000/aris.sock`, registro `datos/usuario/nucleo.log`).
- **Carga en caliente (2 dic):** NO cierres ARIS tras cambiar código. El núcleo vigila sus `.py` (`recarga.py`) y,
  cuando está libre, comprueba que el código nuevo importa y se reinicia solo (mismo PID); la ventana se reconecta
  sola, relanza el núcleo si se cae y el oído. Arranca con la red guardada y se reentrena en segundo plano. Cambiar
  de rama git también la recarga. Solo hay que reabrir la ventana si cambias `ui/` (C#).
- **Git (2 dic):** repo en esta carpeta (`main` + ramas de trabajo; datos, sistema, Biblioteca y binarios fuera).
  Fabián quiere: probar SOLO hablando con la ARIS abierta (nada de núcleos de prueba aparte), ramas y commits, y no
  dejar archivos sueltos; usa `PYTHONDONTWRITEBYTECODE=1`.
- Pruebas: `cd core && ../sistema/linux-x64/python/bin/python3 -m unittest discover -s tests` (171 el 2 dic, 13:00).
- Comprensión: `./aris-consola medir` → examen fijo (`tests/frases_reales.txt`, muy usado para ajustar) y
  **examen honesto** (`tests/frases_nuevas.txt`): **nunca** arregles sus fallos copiando la frase.
- ARIS se entrena sola: «entrénate», «aprende de los datos de github» (se examina antes y después y solo se queda
  con lo aprendido si no empeora). Datos de GitHub en `datos/github/` (MASSIVE, OpenVoiceOS, tldr, TheAlgorithms,
  learnxinyminutes, pyjokes).
- SHORTS (videos) vive en `A.R.I.S/SHORTS` con su `node_modules` dentro; Node y la voz clonada, en `sistema/linux-x64`.
  ARIS deja los videos en `~/Videos` con un `.txt` de descripción y hashtags.
- Correo (Gmail por IMAP: leer en solo lectura; clasificar por importancia; mandar a la papelera SOLO con «aprueba N»;
  en pruebas, rechaza siempre: nunca borres correos reales) y Google Calendar (iCal) ya configurados por Fabián
  (`datos/usuario/correo.json`, `calendario.json`: no los leas; en NTFS no hay permisos 600, Fabián lo sabe y lo eligió).
- **ARIS es portátil (2 dic):** todo vive en su carpeta, nada fuera. `sistema/linux-x64/{python,python-voz,node}`
  (Python 3.13 y 3.11 y Node 22 portátiles con todas sus librerías), `datos/usuario` (aris.db, registros, credenciales),
  `datos/modelos`, `datos/huggingface` (voz clonada), `Biblioteca`, `SHORTS/node_modules`. Rutas en `config.py`;
  las guardadas (proyectos, libros, guion) se arreglan solas con `config.reubicar()` si el disco cambia de nombre o
  de PC; los proyectos se buscan en la misma unidad (`config.UNIDAD`). **No instales nada fuera de la carpeta** ni
  crees enlaces a fuera. Acceso del menú: `./crear-acceso.sh`. Windows: aún no (ver informe 06).
- El disco NAILY es NTFS (permisos no; SQLite en WAL con `synchronous=NORMAL`). Se va la luz a veces: tras un corte,
  comprueba `datos/usuario/aris.db` (`PRAGMA integrity_check`) y los `.npz`; pregunta antes de trabajos de más de 2 min.

## Estado (actualízalo al terminar cada tarea)

**2 dic 2026, ~13:50.** Informes 01–07 hechos. **05:** correo por importancia, papelera con aprobación, tareas sin
terminar. **06:** ARIS portátil (todo en su carpeta: Python/Node portátiles, datos, modelos, biblioteca; rutas que se
arreglan solas; proyectos en la misma unidad). **07:** documentarse en internet y aprenderlo después de responder.
189 pruebas. Comprensión: 96 % fijo / 88 % nuevas. Copias viejas fuera de la carpeta, guardadas hasta que Fabián diga
«bórralas»: `~/.local/share/aris`, `~/.cache/huggingface`, `~/.local/share/uv`, `~/ARIS-Biblioteca` (~7 GB).
En curso: aprender español-inglés con un diccionario (pedido de Fabián).

**2 dic, ~16:50 (informe 08):** se caía porque el núcleo tardaba 47 s en arrancar (reentrenaba) y la ventana esperaba
20 s; y por falta de RAM (7,8 GB sin swap). Hecho: carga en caliente, arranque en ~8 s, ventana que se reconecta,
repo git. Entrenada (87/90), plurales en «qué es», 27 guías reimportadas y documentada en 7 temas de Motorflash.

**2 dic, ~17:25:** skills nuevas (documentos Word/PDF, resumir, ruff, Wikilibros: se bajó el curso de Python; Groq con el
SDK oficial: el proyecto de Fabián bloquea gpt-oss y usa `qwen/qwen3.8-27b`, capa gratuita de 1000 tokens de salida
por minuto). Tareas diarias y examen del 98 %. Primer «aprende de la ia» lanzado a las 17:18.

**Siguiente:**
1. `informes/estudio/plan.md` tareas 0 y 0b (preguntas sobre una orden ejecutan la orden; vigilar examen de nuevas).
2. Pedirle a ARIS que rehaga el guion de las tuplas y el video («haz un video sobre las tuplas», «hazlo con tu voz»)
   y evaluar si aprendió (sin comentarios en inglés, sin frases que remiten a nada).
3. Escribir el **informe 09** (las 15 skills: qué, de dónde, licencias —C y JavaScript de TheAlgorithms son
   GPL-3.0—, evaluación en vivo, lo que cambió de verdad: captura en ~/Pictures/Capturas, nota en
   ~/Documents/Notas de ARIS.md, pestaña de Firefox, ajuste de proyectos a /media/rocko/NAILY/MAMA-FABIAN/PROYECTOS)
   y el **Estudio 01** (medir con `estudio.py`).
4. Seguir `informes/estudio/plan.md` (tareas 1–6, 11–14).
5. Pendiente de Fabián: decidir si borra `/home/rocko/Desktop/SHORTS` (2,8 GB) y las copias viejas de fuera de la carpeta.
6. Windows (informe 06, §6): cuando Fabián lo pida.
