# Instrucciones para Claude: cómo continuar con ARIS

Léelo entero al empezar una sesión nueva. El usuario es **Fabián** (escribe en español, sin tildes; quiere que
ARIS le llame «Señor»). Al empezar, dile en una línea dónde lo dejaste (sección «Estado») y sigue con la lista
**«Para Claude»** del final de `tareas-diarias.md` (lo que vas a hacerle a ARIS, en orden; ARIS no la ejecuta).

## Cómo se prueba (regla de Fabián, 2 dic ~18:20)

- **Las pruebas se hacen con los archivos reales de ARIS y hablándole por el chat a la ARIS abierta**
  (`informes/conversar.py`, ver abajo). Nada de copias de su base de datos, ni núcleos aparte, ni dar algo por bueno
  porque pasan las pruebas automáticas (`core/tests` solo sirve para no romper lo que ya iba).
- **Si algo se rompe al probarlo, se deshace lo que se cambió** (`git checkout -- <archivo>` o `git revert`), se
  comprueba hablándole que vuelve a ir, y se apunta en el informe.

## Tu papel: eres SOLO el profesor de ARIS

- Añades código a ARIS, la **enseñas**, la **entrenas** y la **evalúas**. **Nunca haces su trabajo por ella**:
  el guion, el archivo de props, el render de videos, las búsquedas… los hace ARIS cuando se los piden. No lances a
  mano comandos que ella debería lanzar (render, voz…).
- **Los commits del código de ARIS los haces tú** (decidido por Fabián, 2 dic ~18:00): rama de trabajo, commit al
  terminar cada cambio. Los commits que ARIS haga en proyectos de Fabián cuando él se lo pida son cosa de ella.
- **Evaluar = hablarle a la ARIS abierta** por su socket, como la ventana (`PAUSA=1` para ir más rápido):
  `sistema/linux-x64/python/bin/python3 informes/conversar.py <frases.txt>` (con `PRIVADO=1` si toca el correo:
  oculta el texto de los correos). Nunca des por bueno algo probado solo llamando funciones por dentro.
- Objetivo de Fabián: que ARIS sustituya a la IA en la nube para su uso personal y de trabajo. **Filosofía:** ARIS
  es un **cerebro computacional sin LLM dentro** (código, plantillas, repositorios y redes pequeñas propias); un LLM
  externo solo se usa para **repasarla y corregirla** (entrenarla, revisar lo que aprende), nunca para que hable por
  ella. **Internet:** lo suyo (correo,
  Google Calendar, el tiempo, búsquedas que pida) y, desde el 2 dic (informe 07), **documentarse cuando no sabe algo**
  (`internet.py`: docs oficiales de Python/MDN/Microsoft Learn, Stack Overflow en español, Wikipedia, DuckDuckGo; lo
  guarda en `Biblioteca/Internet/` y lo aprende). Solo se manda el tema buscado.
- **IA externa (desde el 2 dic, ~16:55): solo Groq, como profesora** (`ia.py`, `habilidades/ia_externa.py`). Fabián
  eligió que ARIS **entrene con sus respuestas** («aprende de la ia»: frases nuevas por orden, examen antes/después, se
  tiran las que coinciden con los exámenes) y que le pregunte lo que no sabe («pregúntale a la ia…», se guarda en
  `Biblioteca/Internet/IA (Groq)/`). Modelos en orden (`ia.MODELOS`): `openai/gpt-oss-120b` (Apache 2.0; el proyecto
  de Groq de Fabián lo bloquea) → `qwen/qwen3.8-27b` (el que se usa de verdad) → `openai/gpt-oss-20b`. Capa gratuita:
  ~1000 tokens de salida por minuto.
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
- **ARIS entrena sola con las IAs de Groq** («aprende de la ia», en sus tareas diarias). **Por defecto solo compruebas
  sus avances:** mides, miras el registro y el historial, e informas. No le enseñes ni cambies su código salvo que
  Fabián lo pida o algo esté roto (un fallo, una caída). Nunca arregles el examen de frases nuevas copiando sus frases.
- **`tareas-diarias.md`** (en esta carpeta, fuera de git): una orden por línea («- [ ] mídete»). ARIS las hace al
  abrirse y cada 15 min si cambió el día (`diarias.py`), y apunta detrás de « — » el estado: `[x]` hecha, `[~]` espera
  aprobación, `[!]` no pudo. Las órdenes las escribe Fabián.

## Informes (obligatorio tras cada tarea)

- **Todo lo de los informes va FUERA de ARIS** (Fabián, 3 dic): `/media/rocko/ARIS/Informes ARIS/`. **Nunca** escribas
  informes dentro de `A.R.I.S/`. PDF en `Informes ARIS/AAAA-MM-DD/` (una carpeta por día), su fuente Markdown en
  `Informes ARIS/AAAA-MM-DD/fuentes/`; los del estudio horario en `…/AAAA-MM-DD/estudio/` (fuente en `estudio/fuentes/`).
  El plan y el historial del estudio, en `Informes ARIS/estudio/` (`plan.md`, `historial.jsonl`).
- PDF con `python3 informes/a_pdf.py <md> <pdf>` (los programas sí viven en ARIS: `informes/*.py`);
  revisa una página con `pdftoppm` antes de entregarlo.
- Contenido: qué pidió, qué hiciste y por qué, qué arreglaste, cómo lo mediste (números honestos), errores
  tuyos, qué cambió de verdad, qué queda y archivos tocados.
- Numeración del día: «AAAA-MM-DD - NN - tema.pdf»; estudio: «Estudio NN - fecha hora - tema.pdf».

- **Libro de ARIS (Fabián, 3 dic):** `Informes ARIS/Libro de ARIS/Libro de ARIS.docx`, libro vivo con diagramas de
  flujo, estructura, gráficos y enlaces neuronales reales. **Al terminar cada tarea, además del informe, añádele lo
  nuevo** (capítulo o sección + entrada en el diario). Cómo: `Informes ARIS/Libro de ARIS/fuentes/LEEME.md`.

## Estudio horario (guiarla cada hora)

Desde el 2 dic, ~17:25 la ronda horaria es **solo medir e informar** (regla de arriba): `informes/estudio.py`
(parámetros, CPU/RAM de la ARIS abierta, rapidez, los dos exámenes) e informe en `estudio/` con la evolución
(`informes/estudio/historial.jsonl`). Las tareas de `informes/estudio/plan.md` se hacen solo si Fabián lo pide o
si son un fallo. **La tarea programada (CronCreate) muere al cerrar la sesión: vuelve a crearla** al empezar (cada
hora, minuto 17) y díselo a Fabián.

## Cómo está hecho (lo justo para orientarte; detalles en PROYECTO.md y CEREBRO-PENDIENTE.md)

- Núcleo Python en `core/aris/` (gramática `intenciones.py`, cerebro neuronal `cerebro.py` + `red.py`,
  habilidades en `habilidades/*.py`, cada una con `@habilidad`). Ventana C# en `ui/` (binario `./ARIS`).
- Abrir ARIS: `cd /media/rocko/ARIS/A.R.I.S && setsid nohup ./ARIS > /dev/null 2>&1 < /dev/null &`
  (socket `/run/user/1000/aris.sock`, registro `datos/usuario/nucleo.log`).
- **Carga en caliente (2 dic):** NO cierres ARIS tras cambiar código. El núcleo vigila sus `.py` (`recarga.py`) y,
  cuando está libre, comprueba que el código nuevo importa y se reinicia solo (mismo PID); la ventana se reconecta
  sola, relanza el núcleo si se cae y el oído. Arranca con la red guardada y se reentrena en segundo plano. Cambiar
  de rama git también la recarga. Solo hay que reabrir la ventana si cambias `ui/` (C#).
- **Git (2 dic):** repo en esta carpeta (`main` + ramas de trabajo; datos, sistema, Biblioteca y binarios fuera).
  Fabián quiere: probar SOLO hablando con la ARIS abierta (nada de núcleos de prueba aparte), ramas y commits, y no
  dejar archivos sueltos; usa `PYTHONDONTWRITEBYTECODE=1`.
- Pruebas: `cd core && PYTHONDONTWRITEBYTECODE=1 ../sistema/linux-x64/python/bin/python3 -m unittest discover -s tests`
  (221 el 2 dic, 18:30). La clase `Base` de `test_nucleo.py` aísla el diario de descartes y no llama a Groq.
- **Refinar lo que recibe (2 dic, pedido de Fabián):** `refinar.py` descarta artículos de otro tema (por el título),
  frases que no responden (preguntas retóricas, «como veremos…», remisiones), frases de otro lenguaje de programación,
  y «por qué»/«diferencia» sin una causa o un contraste. Lo usan `biblioteca.responder`, `internet.documentar` y
  `saber.documentarse`; antes de guardar algo de internet, Groq lo repasa (solo sí/no). Lo descartado se apunta en
  `datos/usuario/descartes-informacion.md`.
- **Base de hechos y redactor (2 dic, puntos 1 y 2 aprobados por Fabián):** `conceptos.py` (mapa v4) saca también
  propiedades («las tuplas son inmutables»), negaciones, capacidades («pueden usarse como claves»), acciones y causas,
  con enumeraciones. `redactar.py` arma la ficha de un concepto (cuántas fuentes dicen cada hecho; calla las
  contradicciones) y **redacta frases propias** para «diferencia entre X e Y», «por qué…» y «qué es X» con
  `gramatica.py` (artículos, género, número, concordancia); la red del redactor pone conectores. Si no sabe lo
  bastante, devuelve None y se responde como antes. Lo usan `libros_buscar`, `definir` y `responder_dudosa`.
  `biblioteca.raiz` usa un raizador por hilo (el compartido se rompía al rehacer el mapa en segundo plano).
- `core/aris/descartes.py` (sin commit, sin conectar): borrador de una sesión anterior para un «diario de descartes»
  del entrenamiento con la IA; usa parámetros de `ia.generar` que no existen. Pregunta a Fabián antes de seguirlo.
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
- **Desde el 3 dic ARIS vive en la partición `ARIS`** (`/media/rocko/ARIS`, ext4 en el disco interno `sda2`, montada
  sola al arrancar por `/etc/fstab`). Antes estaba en NAILY (NTFS). Proyectos y cosas del trabajo de Fabián también van en
  esta partición (para no llenar `/` ni `/home`); todo lo de ARIS, dentro de `A.R.I.S/`. SQLite en WAL con
  `synchronous=NORMAL`. Se va la luz a veces: tras un corte,
  comprueba `datos/usuario/aris.db` (`PRAGMA integrity_check`) y los `.npz`; pregunta antes de trabajos de más de 2 min.

## Estado (actualízalo al terminar cada tarea; lo pasado está en los informes)

**3 dic 2026, ~12:10 (rama `interfaz-jarvis`, commits `68cd6de`, `c348f94`; informe 05).** Interfaz nueva estilo
JARVIS (`ui/Ventana.cs`, `Esfera.cs`, `Hud.cs`, `Monitor.cs`): izquierda sistema (CPU/RAM/GPU por frecuencia/red/
discos/ARIS), «dónde estoy mirando» (mensaje `contexto`) y plan A/B (mensaje `plan`; «usa la opción B»); centro la
esfera con partículas; derecha el chat. 29 % de un hilo en reposo. **Recompilar: cierra antes la ventana** (si se
sobrescribe el binario abierto, el núcleo cae). Accesos del menú y escritorio rehechos (apuntaban a NAILY).
Solicitud de empleo **por correo** (`habilidades/cartas.py`: carta_crear, correo_direccion, correo_enviar ROJO;
`correo.enviar` por SMTP; CV en español de ~/Documents). En pruebas, **rechaza siempre** el envío. Arreglados los
fallos de la conversación de Fabián (tareas, «la de pdf», rutas pegadas, «aris» al final…; ver informe 05).
Fabián pidió (3 dic, ~11:50) **revisar sus conversaciones mientras habla con ARIS y arreglar lo que falle**: se
vigila la tabla `episodios` (solo lectura). Examen 11:09: 96,7 % / **80 %** (bajó). Queda la lista de mejoras de
Fabián (base de hechos, redactar, corregir con Groq, código por piezas…), que va después de la interfaz.

**3 dic 2026, ~08:55 (rama `memoria-conversacion`).** Fabián pidió arreglar «no recuerda nada después de 2 mensajes».
Diagnóstico hablándole: la base de datos estaba sana y guardaba todo (`episodios`), pero **nadie leía la conversación**:
el contexto vivía solo en la RAM (un único «tema/última orden»), se perdía en cada recarga en caliente, y lo que Fabián
contaba de sí mismo sin decir «recuerda» no se guardaba. Arreglado: índice FTS5 de la conversación
(`episodios_fts`), tabla `perfil` («mi perro se llama…», «trabajo en…», «me gusta…»), contexto guardado en `ajustes`
tras cada turno y recuperado al arrancar, habilidades `conversacion` («de qué hablábamos», «qué hablamos ayer»),
`perfil_decir`, `perfil_preguntar` y respaldo `_sobre_ti` en `nucleo.py` (pregunta con «mi/yo» + palabra del perfil →
responde del perfil). Al contar lo de Fabián: **coherente o nada** (`contar_turno`: con sus palabras si lo entendió,
o cita literal «…»; `texto.a_tu` para pasar a «tu/ti»; nunca cambiar pronombres a ciegas). Probado hablándole
(`informes/estudio/memoria-*.txt`). Micrófono: estaba **silenciado** en PipeWire y luego saturado (ganancia +30 dB y
boost +36 dB); quedó sin silencio, boost 0 y captura 80 %. Falta que Fabián lo pruebe hablando.
**Navegador interno (3 dic, ~09:30):** ARIS busca, lee y aprende por dentro con su propio Firefox sin ventana
(`navegador.py`; motor en `sistema/linux-x64/navegador`, perfil en `datos/usuario/navegador`), nunca con el Firefox de
Fabián salvo que lo pida («en mi navegador») o sea para verlo él (YouTube, mapas, tiendas). Se cierra solo tras 3 min.
**ARIS no dice las fuentes** en sus respuestas (pedido de Fabián); las da si pregunta «¿de dónde lo sacaste?» (en
videos y documentos sí van, por las licencias). Pruebas siempre **hablándole**, como habla Fabián (`informes/estudio/`).
**Control del PC (3 dic, ~10:40, commits `7cddcbd` y siguiente):** `planificador.py` (varias órdenes en una frase,
rutas dichas de memoria, archivos por parecido —los números mandan—, erratas), `ventanas.py` (X11), `habilidades/trabajo.py`
(abrir/leer/copiar documentos, pantalla completa, crear archivos, apagar/cerrar sesión, consola visible: lo que borra,
apaga o toca el sistema pide «aprueba N»). «Está en tal carpeta, haz lo que te pedí» repite el plan allí (el plan
sobrevive a la recarga). **Programas por lo que hacen** (`aplicaciones.py`, pedido de Fabián: «editor de video» → el
que tenga; si no hay, lo dice): categorías y descripciones de las fichas .desktop + diccionario; abrir y cerrar.
**Nunca cierra la terminal donde corre Claude** (`_con_claude_dentro`). Resumir una sección de un documento («día 19 del bloque 7») y abrir una terminal con Claude (commit `1d9f4be`). Falta: ratón y teclado.
**Pruebas que abren ventanas (Fabián, 3 dic):** verifica y después pídele a ARIS que cierre lo que abrió («cierra el
editor de video»); no dejes nada abierto en su pantalla ni cierres lo que abrió él (la Okular del bloque 7 es suya).
Una pantalla virtual (Xvfb) necesitaría instalarla en el sistema: solo si Fabián dice que sí.
**Cierre de la sesión del 3 dic (~11:00).** Hecho y en informes 03 y 04 + libro. Pendiente:
(a) Fabián preguntó cómo hacer que ARIS le dé sus instrucciones a Claude en la consola que ella abre; propuesto
`claude "instrucción"` al abrir + «dile a Claude que…» por D-Bus de Konsole (sendText a esa sesión) — **esperando su sí**;
(b) poner al día los 8 tests viejos que esperan «Di X» (fallaban ya antes del 3 dic); (c) `/media/rocko/ARIS/Proyectos/
fundamentos.php` (vacío, de una prueba con frase de Fabián): preguntar si se borra; (d) pantalla virtual Xvfb para
pruebas: solo con su sí; (e) objetivo 3 del día 21 sale cortado por salto de página del PDF.
**Siguiente (pedido de Fabián, en este orden):** control del PC (ratón y teclado) (ratón, teclado, ventanas, X11), WhatsApp e Instagram
con el navegador interno (le da igual el riesgo de bloqueo), planificador + ejecutor seq2seq con lo que ya tiene ARIS,
y al final rehacer la interfaz (`ui/`, C#): chat a un lado, tiempo estimado de las tareas, «ARIS» bajo la esfera,
partículas en órbita al hablar, medidor de RAM/disco/CPU/red, carpeta de trabajo y una consola bash.
**Fabián habla con ARIS a la vez que tú:** sus frases salen en la conversación (p. ej. «Yo vivo en Cuba, Provincia -
Municipio Camaguey»). No borres ni toques lo suyo; los datos inventados de tus pruebas, sí, al terminar.

**2 dic 2026, ~18:25.** Informes 01–09 hechos (faltan los de refinar y redactor). Última nota (17:48): 97,8 % fijo
/ 86 % nuevas; objetivo 98 % en los dos. Hecho hoy por la tarde: `refinar.py` (descartar basura) y base de hechos +
redactor. **Probado hablándole:** «por qué las tuplas pueden ser claves de diccionario» → «Las tuplas pueden usarse como
claves de diccionario porque son inmutables.»; «qué es una lista» → «Una lista es una secuencia. Es mutable.»; «por qué
las listas son mutables» → redactada. **Falla:** la red de intenciones manda «explícame la diferencia entre una lista y
una tupla» y «qué es una tupla» a video_guion, así que el redactor no llega a verlas (tarea 3 de «Para Claude»).
Copias viejas fuera de la carpeta: el 3 dic Fabián pidió borrar Chatterbox, LibreTranslate y Argos (se borraron
`~/.cache/huggingface` y `~/.local/share/aris/shorts/voz-venv`; ARIS conserva su voz clonada en `datos/huggingface`).
Quedan `~/.local/share/aris` (~2 GB) y `~/.local/share/uv`, hasta que Fabián diga «bórralas».

**Siguiente:** la lista «Para Claude» del final de `tareas-diarias.md` (manda sobre la de abajo, que es la vieja).

**Lista vieja (repasar con la de tareas-diarias):**
1. Que una pregunta («qué es X») no ejecute una orden (tarea 0 de `plan.md`): es un fallo, se puede arreglar.
   Las tareas diarias marcan `[x]` aunque ARIS no entienda la orden («¿Qué es esto?»): fallo de `diarias.py`.
2. Pedirle a ARIS que rehaga el guion de las tuplas y el video («haz un video sobre las tuplas», «hazlo con tu voz»)
   y evaluar si aprendió (sin comentarios en inglés, sin frases que remiten a nada).
3. Escribir el **informe 10** (las 15 skills: qué, de dónde, licencias —C y JavaScript de TheAlgorithms son
   GPL-3.0—, evaluación en vivo, lo que cambió de verdad: captura en ~/Pictures/Capturas, nota en
   ~/Documents/Notas de ARIS.md, pestaña de Firefox, ajuste de proyectos a /media/rocko/NAILY/MAMA-FABIAN/PROYECTOS)
   y el **Estudio 01** (medir con `estudio.py`).
4. Seguir `informes/estudio/plan.md` (tareas 1–6, 11–14).
5. Pendiente de Fabián: decidir si borra `/home/rocko/Desktop/SHORTS` (2,8 GB) y las copias viejas de fuera de la carpeta.
6. Windows (informe 06, §6): cuando Fabián lo pida.
