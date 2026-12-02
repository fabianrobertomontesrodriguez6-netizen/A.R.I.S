# A.R.I.S — Artificial Resident In Silice

Asistente personal de escritorio al estilo JARVIS, **totalmente local y sin LLM**.
Se controla por voz, recuerda todo en una base de datos SQLite, aprende de mis
hábitos y de los libros que le doy, y actúa sobre el PC de forma semiautónoma:
hace sola lo seguro, avisa de lo intermedio y me deja a mí lo delicado.

## 1. Objetivos

- Órdenes por voz en español y respuesta hablada.
- Memoria permanente: conversaciones, hechos sobre mí, acciones y habilidades.
- Actuar sobre el sistema (archivos, programas, paquetes, servicios, documentos).
- Aprender de mí con machine learning clásico entrenado en la propia máquina.
- Consultar una biblioteca de libros y ayudarme a estudiar sus temas.
- Presencia visual en el escritorio al iniciarla.
- Distribuirse como AppImage para cualquier Linux.

## 2. Lo que NO es

- No usa LLM. Funciona sin internet, salvo para lo tuyo que vive fuera: tu correo, tu Google Calendar y las
  búsquedas web que le pidas (decisión del 2 dic 2026). Esas credenciales se guardan solo en este PC.
- No conversa libremente ni redacta texto original: entiende órdenes, busca,
  cita, rellena plantillas y ejecuta.
- No explica un tema con sus propias palabras: localiza y lee lo que dicen mis
  libros y mis notas.

## 3. Hardware objetivo

| Componente | Valor |
|---|---|
| CPU | Intel i5-2430M (2 núcleos / 4 hilos, sin AVX2) |
| RAM | 8 GB |
| Disco | HDD 1 TB 7200 RPM |
| GPU | Integrada, no se usa |

Presupuesto: ARIS completa por debajo de 1 GB de RAM en reposo y respuesta a
órdenes conocidas en menos de 1 segundo tras terminar de hablar.

## 4. Arquitectura

Cuatro procesos que se comunican por un socket Unix con mensajes JSON (una
línea por mensaje). Cada uno se puede arrancar y probar por separado.

| Proceso | Lenguaje | Responsabilidad |
|---|---|---|
| `aris-core` | Python | Cerebro: intenciones, memoria, habilidades, sensores, planificador, aprendizaje, biblioteca |
| `aris-ui` | C# (Avalonia) | Forma en el escritorio: orbe animado, cola de aprobaciones, historial, ajustes, bandeja |
| `aris-audio` | C++ | Tiempo real: micrófono, palabra de activación, transcripción, síntesis de voz |
| `aris-root` | C++ | Ayudante con privilegios que solo ejecuta una lista blanca de acciones |

Flujo de una orden:

```
micrófono -> aris-audio (activación + transcripción) -> aris-core
aris-core: intención -> permiso -> habilidad -> registro en la base de datos
aris-core -> aris-audio (voz) y aris-ui (estado visual)
```

### Protocolo de mensajes

Definido en `core/aris/protocolo.py`. Cada mensaje lleva `id`, `tipo`, `origen`,
`datos` y, si responde a otro, `re`. El socket está en `$XDG_RUNTIME_DIR/aris.sock`.

| Tipo | Sentido | Datos |
|---|---|---|
| `texto_oido` | audio/ui → core | `texto` |
| `decir` | core → audio/ui | `texto` |
| `estado` | cualquiera | `estado`: reposo, escuchando, pensando, hablando |
| `aviso` | core → ui | `texto`, `habilidad` (acción de nivel amarillo ya hecha) |
| `pedir_aprobacion` | core → ui | `pendiente`, `descripcion`, `habilidad` |
| `respuesta_aprobacion` | ui → core | `pendiente`, `aprobado` |
| `pendiente_cerrado` | core → ui | `pendiente`, `estado`: aprobado o rechazado |
| `evento_sensor` | sensores → core | `sensor` y sus valores |
| `accion_root` | core → root | `accion`, `parametros` |
| `resultado` | root → core | `ok`, `salida` |
| `error` | cualquiera | `texto` |

## 5. Componentes

### 5.1 Voz

- Palabra de activación: "ARIS". No está en el vocabulario de Vosk, que la
  transcribe como "aries" o "ares"; el oído acepta esas variantes.
- Transcripción: Vosk, modelo pequeño de español (menos de 1 s por frase en el i5).
- Síntesis: Piper, voz femenina `es_ES-sharvard-medium` (hablante F), unos 0,4 s
  hasta el primer audio. Alternativa de más calidad y tres veces más lenta:
  `es_AR-daniela-high` (`ARIS_VOZ=...daniela-high.onnx ARIS_HABLANTE=`).
- Son redes neuronales pequeñas; no son LLM y corren en CPU sin internet.
- `instalar.sh` descarga todo una vez a `~/.local/share/aris/` (unos 550 MB).
- Hoy la voz y el oído son módulos Python (`voz.py`, `oido.py`); `aris-audio`
  en C++ los sustituirá con el mismo protocolo.

### 5.2 Comprensión de órdenes (`aris-core`)

1. Normalización de mi forma de escribir (`texto.py`): abreviaturas (q, xq, pa),
   muletillas («ya», «dale»), cortesía («me puedes abrir…» → «abre…») y erratas
   en la orden.
2. Gramática de comandos para las órdenes exactas.
3. Clasificador de intención: vecino más cercano que mezcla trigramas de letras
   y **sentido** (embeddings `paraphrase-multilingual-MiniLM-L12-v2`, ONNX
   cuantizado, ~120 MB, `sentido.py`). Entiende formas de pedir algo que nunca
   ha visto; las letras evitan confundir órdenes opuestas («abre»/«cierra»).
4. Extracción de parámetros con patrones (rutas, nombres, fechas, números).
5. Si falta un dato, lo pregunta («¿Qué abro?») y espera la respuesta.
6. Hilo de la conversación: «¿y en PHP?», «¿y las tuplas?», «¿por qué?»,
   «dame un ejemplo», «repite», «otra vez», «ciérralo».
7. Si no entiende algo y lo reformulo, ofrece aprenderlo («di sí»).

**Respuestas desde los libros:** búsqueda híbrida (BM25 + parecido de sentido
entre pasajes; los vectores se calculan una vez en segundo plano y se guardan
en la tabla `vectores`). La respuesta se compone con las 2-3 mejores frases de
varios pasajes, sin repetir ideas (MMR), limpias de notas y pies de figura, y
unidas con conectores; al final, las fuentes. Cada idea es literal de un libro.

**Ayudante de código** (`habilidades/codigo.py`): «trabajo en /ruta», «revisa el 7»
(→ `Ej-7.php`), «revisa todo», «llévame al error». Pasa los analizadores reales
(php -l, compilar + pyflakes, bash -n / shellcheck, gcc/g++, node --check,
dotnet build), traduce los errores al español, enseña las líneas implicadas y
avisa del «;» olvidado en la línea anterior. No entiende la lógica del programa.

**Wikipedia sin conexión** (`wikipedia.py`, `datos/wikipedia/*.zim`, Kiwix
«mini», ~3,8 GB): «quién fue…», «dónde queda…», «cuándo nació…», «… en
Wikipedia»; y respaldo de «qué es…» cuando los libros no dicen nada claro.

**Mapa de conceptos** (`conceptos.py`, tabla `relaciones`): relaciones
«X es un Y», «X tiene Y», «X sirve para Y» sacadas de los libros y de lo que le
cuento. Responde «¿es una lista una secuencia?», «¿qué tipos de secuencia hay?»,
«¿qué relación hay entre A y B?», «mapa de X», justificando cada paso con la
frase literal. «Qué es X» usa primero estas frases como definición.

**Aprender de noche** (`noche.py`, tabla `dudas`): cada frase no entendida se
anota; una vez al día (desde las 2:00, con 20 min sin usar el PC) agrupa las
que significan lo mismo, sugiere la orden más parecida, pone al día libros,
vectores y mapa. Al saludar avisa; «repasemos tus dudas» las pregunta una a
una («sí» / «no» / «eso significa…»).

**Cerebro neuronal** (`red.py`, `cerebro.py`, pesos en `A.R.I.S/datos/cerebro/`): tres redes
pequeñas escritas con numpy (bolsa de rasgos con hash → capa oculta → softmax, Adam), entrenadas
en el propio PC en segundos. No es un LLM: no inventa texto, decide.
1. **Intenciones.** Aprende de los ejemplos de órdenes (con variantes: erratas, «porfa», «oye
   aris»…), de las órdenes enseñadas y de lo que NO es una orden: frases de charla, galimatías y
   ~1500 frases de los libros. Decide junto al clasificador de siempre: si la red ve que no es
   una orden, no se dispara ninguna («creo que me falta un punto y coma» ya no es «qué hay
   pendiente»); si coinciden, la confianza sube. Solo corrige al clasificador cuando este también
   ve algo parecido (con frases muy raras una red pequeña se equivoca muy segura).
2. **Etiquetador.** Marca palabra a palabra el dato de la orden cuando la gramática no la
   entendió («necesito el firefox» → firefox; «quiero abrir un programa» → lo pregunta).
3. **Redactor.** Aprende de los libros qué conector une dos frases. Medido en sus frases: solo
   es fiable con «Por ejemplo» y los de secuencia («Luego») cuando está muy segura (~62-65 %);
   ahí decide ella y en lo demás se unen como siempre. Probado: añadirle el sentido de las
   frases no compensa en el i5 (más de 10 min para vectorizar las parejas).
Se reentrenan solas cuando cambian sus datos (órdenes enseñadas, libros) y de noche.
4. **Lineal sobre el sentido** (`Lineal` en `cerebro.py`): regresión logística sobre el vector
   MiniLM de la frase. Tercer voto: rescata paráfrasis que la red de rasgos vetaba como «no es una
   orden» («arráncame el vscode») y distingue mejor órdenes opuestas («ya terminé con firefox» →
   cerrar). Medido: del 73 % al 82 % en `tests/frases_reales.txt`, sin falsas órdenes nuevas.

**Aprender cada hora** (`aprendizaje.py`, tabla `correcciones`): cada hora, con el PC 3 min sin
usar, ARIS reentrena con lo que no sabía: correcciones («eso significa…», «sí» a sus propuestas,
repaso de dudas) y órdenes que entendió por parecido sin que le dijeras que estaban mal. Mide la
red nueva contra la vieja con `tests/frases_reales.txt` y la descarta si acierta menos (junto con
las confirmaciones implícitas que la empeoraron). Después agrupa las frases no entendidas para
preguntártelas. Tras una orden mal entendida, «no, eso no» la apunta como duda y «eso significa…»
la corrige en el momento.

**Videos cortos sin internet** (`videos.py`, `habilidades/videos.py`, programa SHORTS en
`A.R.I.S/SHORTS`, con sus programas pesados en `~/.local/share/aris/shorts`): ARIS escribe o lee un guion en texto (`SHORTS/guiones-aris/<nombre>.md`), lo
graba con **tu voz clonada** (Chatterbox, ~4 min por escena en el i5) o con **la suya** (Piper, segundos),
y renderiza el MP4 vertical con Remotion (composición `ShortAris`, ~6 min para 35 s). Todo offline:
`HF_HUB_OFFLINE=1`, Chrome headless y dependencias ya están en el disco. Corre en segundo plano y
avisa al terminar; si editas una escena, solo vuelve a grabar esa. **El video terminado va a `~/Videos`**
con su nombre («Los diccionarios en 30 segundos.mp4») y un `.txt` al lado con la descripción (lo que dice
el video), los créditos de los libros (su licencia lo pide) y hashtags del tema y del lenguaje. «haz un video sobre X» prepara el
guion con frases literales de tus libros (con la fuente); revísalo antes de grabar: a veces el
ejemplo de código no es el ideal y los libros CC BY-NC-SA (Pro Git, Python para todos) no permiten
monetizar.

**Tú** (`habilidades/persona.py`): «me llamo Fabián, pero dime Señor o Mr», «llámame jefe», «cómo me
llamo». Saluda, agradece y se despide con tu trato. «En formato 12 horas» cambia cómo dice la hora.

**Código de muestra** (`habilidades/plantillas.py`): «hazme un hola mundo en python», «un bucle for en
PHP», «hola mundo en 3 lenguajes», y luego «¿y en C?» o «¿y un while?». Hola mundo, for, while, if,
función, clase y leer del teclado en Python, C, C++, C#, PHP, JavaScript, Java y Bash. Son plantillas
fijas escritas a mano: no inventa código.

**Conversación más natural:** si cambias de tema en mitad de un repaso, deja la pregunta sin nota; si
le respondes con una frase que no es el dato que pidió («dímelo aquí»), no la toma como nombre; cuando no
entiende, varía la frase y propone la orden que sospecha. Las respuestas de los libros no empiezan por
trozos cortados ni por «Esto…», y avisa si tus libros no hablan de un tema en el lenguaje que pides.
«Borra el proyecto que creaste» encuentra la carpeta (con aprobación). «Pon el modo avión», también con
aprobación.

**Correo y calendario** (`correo.py`, `habilidades/correo.py`): tu correo por IMAP (Gmail con contraseña
de aplicación, Outlook, Yahoo, Nauta…) y tu Google Calendar por su dirección secreta iCal. Para leer, abre el
buzón en modo lectura y lee sin marcar nada; no envía. Lo único que cambia es **mandar a la papelera** lo que
tú apruebas («borra el correo 2» → «aprueba N»): lo mueve a la Papelera de tu proveedor (Gmail la guarda
30 días), nunca borra para siempre, y antes comprueba que cada número sigue siendo ese correo. **Clasifica por
importancia** (importante / normal / poco importante) con reglas que explica (asunto, envíos masivos con
`List-Unsubscribe`, remitentes automáticos, personas, conversaciones) y, por encima, con lo que tú le enseñas
(«los correos de X son importantes», «…no me importan»; tabla `correo_reglas`). Cada 5 minutos mira si hay correo
nuevo y te avisa (notificación y voz, en voz solo de 8:00 a 23:00; «Correo importante de …» si lo es); 15 minutos antes de cada evento, igual.
El saludo dice cuántos correos sin leer tienes. Se conecta con `./aris-consola correo` y
`./aris-consola calendario` (la contraseña no se ve; se guarda en `~/.local/share/aris/*.json` con permisos 600).

**Memoria por fechas:** «qué hice ayer», «qué abrí esta mañana», «qué hicimos el lunes»,
«abre lo que tenía abierto ayer», «haz lo mismo que ayer» (si hay de todo, pregunta cuál).
«Otra vez» funciona también tras reiniciar.

**Dónde vive cada cosa:** todo lo grande de ARIS en `A.R.I.S/datos/`
(Wikipedia, modelo de sentido, caché del sentido, pesos del cerebro). En `~/.local/share/aris`
quedan solo el entorno de Python (un venv no funciona en NTFS), la base
`aris.db`, la voz y el oído.

### 5.3 Memoria (SQLite)

| Tabla | Contenido |
|---|---|
| `episodios` | Todo lo que digo, lo que responde y lo que hace, con fecha |
| `hechos` | Preferencias, rutas, contactos, datos sobre mí |
| `habilidades` | Rutinas enseñadas o aprendidas, con sus pasos |
| `acciones` | Registro de cada acción con su reversa cuando exista |
| `pendientes` | Cosas preparadas que esperan mi aprobación |
| `tareas` | Lo que empecé y cómo acabó: en curso, hecha, fallida, interrumpida (se cerró ARIS o se fue la luz), a medias (pregunté un dato y no llegó), descartada o retomada. Al arrancar, lo «en curso» de una ARIS que ya no existe pasa a interrumpido |
| `libros`, `fragmentos` | Biblioteca indexada (ver 5.6) |

Búsqueda de texto con FTS5.

### 5.4 Habilidades

Herramientas tipadas, nunca shell libre:

- Archivos: buscar, abrir, mover, copiar, renombrar, papelera.
- Programas y ventanas: abrir, cerrar, enfocar.
- Sistema: volumen, brillo, red, batería, procesos, servicios, paquetes.
- Documentos: crear desde plantillas (Jinja2), editar por órdenes, dictado,
  exportar a PDF/DOCX (pandoc, LibreOffice sin interfaz).
- Recordatorios, alarmas y agenda.
- Biblioteca: buscar, leer en voz alta, resumir, repasar.

### 5.5 Aprendizaje

- **Enseñanza directa:** "cuando diga *modo trabajo* haz esto y esto" se guarda
  como habilidad.
- **Hábitos:** modelo de frecuencia por hora, día y aplicación abierta para
  anticipar lo que suelo pedir.
- **Corrección:** las frases que corrijo reentrenan el clasificador de noche.
- **Autocompletado:** modelo de n-gramas entrenado con mis textos y comandos.

### 5.6 Biblioteca

**Hecha** (`core/aris/biblioteca.py`). Lo que se copie en `~/ARIS-Biblioteca/`
(PDF, EPUB, TXT, Markdown, DOCX, HTML) se lee solo al arrancar y cada 2 minutos;
también se puede pedir «añade el libro /ruta/archivo.pdf» para leerlo donde esté.

| Función | Técnica |
|---|---|
| Lectura de PDF | PyMuPDF; párrafos reconstruidos por posición y fuente de cada línea (tamaño, negrita, monoespaciado = código); sin cabeceras ni pies repetidos |
| Lectura de TXT/MD | Títulos reST y Markdown como capítulos; «término + bloque sangrado» (glosarios, firmas de funciones) como definición |
| Pasajes | Fragmentos de ~180 palabras con libro, capítulo, página o línea |
| Buscar | FTS5 con BM25 sobre raíces (Snowball español), sinónimos español-inglés de programación a mitad de peso, más peso si el término está en el título del libro o del capítulo |
| Responder | Mejor frase literal por pasaje según los términos de la pregunta; definiciones («X es un…», glosarios) primero; frases en inglés al final |
| Prioridad | «prefiere el libro X»: sus pasajes puntúan ×1,5 y las fichas salen de ellos |
| Resumir | TextRank sobre las frases del capítulo, del libro o de un tema |
| Repaso | Fichas sacadas de las definiciones; cajas de Leitner (acierto: 1, 2, 4… días; fallo: 10 min) |
| Relacionar | Qué libros tienen más pasajes sobre un tema |

Medido en el i5: indexar los 9 libros de programación (unos 23 MB, 9618 pasajes,
6271 definiciones) tarda 84 s una sola vez; cada pregunta tarda unos 0,2 s.

Libros incluidos, todos con licencia libre: documentación oficial de Python 3.13
en español (tutorial, glosario, biblioteca estándar, referencia, guías, preguntas
frecuentes, instalación), *Pro Git* en español (CC BY-NC-SA) y *Python para
todos* de Charles Severance (CC BY-NC-SA). Parte de la documentación de Python
sigue en inglés porque su traducción no está completa.

Mejoras posibles, todas sin LLM:

1. **Preguntas con otras palabras:** un modelo de embeddings multilingüe pequeño
   (unos 120 MB) con `sqlite-vec`, indexado de noche.
2. **Respuesta directa:** modelo extractivo de preguntas y respuestas (BERT
   español destilado) que señala la frase exacta del libro.
3. **Mis explicaciones:** lo que yo le dicto queda como nota enlazada al tema.

Límite que queda: no genera explicaciones originales ni responde lo que el
libro no dice; a veces la mejor frase no es la ideal y hay que pedir «otro».

### 5.7 Autonomía

Demonio systemd de usuario con sensores: cambios en carpetas, disco, batería,
temperatura, hora, agenda, inactividad.

| Nivel | Qué hace | Ejemplos |
|---|---|---|
| Verde | Lo hace sola | Leer, buscar, organizar, indexar, recordar |
| Amarillo | Lo hace y me avisa | Mover archivos, instalar desde repositorios, reiniciar servicios de usuario |
| Rojo | Espera mi aprobación | Borrar, cualquier acción con root, red, enviar mensajes |

- Lo rojo queda en `pendientes`, preparado, y lo apruebo por voz o clic.
- Toda acción se registra; papelera en lugar de borrado, copia antes de editar.
- Trabajo nocturno con el PC inactivo: indexar libros, reentrenar modelos,
  consolidar memoria, resumen del día.

### 5.8 Privilegios (`aris-root`)

- `aris-core` corre sin privilegios.
- `aris-root` se instala una vez con permisos de administrador y solo acepta
  acciones de una lista blanca con parámetros validados.
- Ninguna acción con root se ejecuta sin pasar por el nivel rojo.

### 5.9 Interfaz (`aris-ui`)

- Orbe o panel que cambia según el estado: en reposo, escuchando, pensando,
  hablando, esperando aprobación.
- Ventanas: pendientes, historial, biblioteca, habilidades, ajustes.
- Entrada por texto como alternativa a la voz.

## 6. Empaquetado

- AppImage con Python embebido, .NET autocontenido y binarios C++.
- Los modelos de voz se descargan en el primer arranque a
  `~/.local/share/aris/`; la base de datos vive ahí también.
- Desarrollar en una partición ext4: el disco NAILY (NTFS) no guarda permisos (todo sale rwx) y va lento
  con miles de archivos pequeños. Los enlaces simbólicos sí funcionan (comprobado el 2 dic 2026).

## 7. Fases

1. **Hecha.** Protocolo y `aris-core`: SQLite, intenciones, permisos, órdenes
   enseñables.
2. **Hecha de forma provisional en Python.** Voz femenina y oído por micrófono.
3. **Hecha (primera versión).** `aris-ui` en C# con Avalonia.
4. **Hecha.** Biblioteca: lectura, búsqueda, respuestas con cita, resúmenes,
   lectura en voz alta, repaso con fichas. Proyectos de programación.
5. `aris-audio` en C++ y `aris-root`.
6. Sensores, hábitos y proactividad.
7. Embeddings y autocompletado. **Hecho en parte:** embeddings y cerebro neuronal.
8. AppImage.

## 8. Cómo usarla hoy

Doble clic en `ARIS` (o en el icono A.R.I.S del escritorio o del menú). La
ventana arranca el núcleo, la voz y el micrófono, y los apaga al cerrarse.

### Qué le puedo decir

| Para | Ejemplos |
|---|---|
| Aprender de los libros | «qué es una tupla», «cómo creo una rama en git», «para qué sirve el bucle while», «qué dicen mis libros sobre expresiones regulares», «qué libros hablan de funciones» |
| Seguir una respuesta | «otro», «léelo», «sigue leyendo», «ábrelo» (abre el PDF en la página) |
| Resumir | «resume el capítulo 4 del tutorial», «resume eso», «de qué trata el libro pro git» |
| Que me lea | «lee el libro python para todos», luego «sigue leyendo» |
| Repasar | «pregúntame», «pregúntame sobre git», «no sé», «otra», «cómo voy» |
| Biblioteca | «qué libros tienes», «actualiza la biblioteca», «añade el libro /ruta.pdf», «prefiere el libro X», «olvida el libro X», «abre la biblioteca» |
| Programar | «crea un proyecto de python llamado X» (también C, C++, C#), «abre el proyecto X», «qué proyectos tengo», «abre mis proyectos», «mi editor es kate» |
| Equipo | «abre firefox», «abre la carpeta de descargas», «busca informe», «cierra firefox», «sube el volumen», «cómo está el sistema» |
| Memoria | «recuerda que…», «qué sabes de…», «recuérdame … en 10 minutos», «qué recordatorios tengo» |
| Enseñarle | «cuando diga X haz A y luego B», «eso significa …» (tras algo que no entendió), «qué te he enseñado», «olvida X» |
| Permisos | «qué hay pendiente», «aprueba 3», «rechaza 3», «qué hiciste hoy» |
| Tareas sin terminar | «¿qué quedó pendiente?», «¿en qué nos quedamos?», «retoma la tarea 2», «descarta la tarea 1», «olvida todas las tareas» (el saludo avisa si quedó alguna) |
| Videos | «haz un video sobre las tuplas», «edita el guion», «nuevo guion sobre docker», «haz el video», «hazlo con tu voz» (rápido, voz de ARIS), «cómo va el video», «cancela el video», «abre el video», «qué videos tengo», «renderiza el short 6», «pronuncia docker como dóquer» |
| Memoria por fechas | «qué hice ayer», «qué abrí esta mañana», «abre lo que tenía abierto ayer», «haz lo mismo que ayer» |
| Corregirla | «no, eso no» (tras una orden mal entendida), luego «eso significa …» |
| Tú | «me llamo …», «llámame Señor», «cómo me llamo», «en formato 12 horas» |
| Correo | «¿tengo correos nuevos?», «léeme el 1», «léeme el último correo», «busca correos del banco», «lee el correo de Juan» |
| Correo: importancia | «clasifica mis correos», «¿tengo algún correo importante?», «¿qué correos puedo borrar?», «los correos del banco son importantes», «los correos de amazon no me importan», «marca el correo 3 como importante», «los correos de X son normales» (quita la regla) |
| Correo: papelera (con aprobación) | «borra el correo 2», «borra el 1 y el 3», «borra el último correo», «borra los correos de amazon», «borra los correos poco importantes», «limpia mi bandeja de entrada» |
| Calendario | «¿qué tengo hoy?», «¿qué tengo mañana?», «mi agenda de esta semana», «¿cuál es mi próxima reunión?» |
| Código de muestra | «hazme un hola mundo en python», «un bucle for en php», «¿y en C?», «¿y un while?» |

### Ya enseñado

- Proyectos en `/media/rocko/NAILY/PROYECTOS`, editor Visual Studio Code.
- Libros preferidos: Python - Tutorial, Python para todos, Pro Git, Python - Glosario.
- Rutinas: «modo programar» (abre VS Code y la terminal), «quiero programar» y
  «a programar» (lo mismo), «buenos días» (saludo, fecha, recordatorios,
  pendientes y estado del equipo), «hora de estudiar», «repasa git»,
  «repasa python», «abre la documentación de python».

### Desarrollo

```
./instalar.sh                 # una vez: voz, oído y lectura de PDF
./ui/compilar.sh              # regenera el binario ARIS (necesita .NET SDK en ~/.dotnet)
./aris-consola servir         # núcleo con voz, sin ventana
./aris-consola chat           # órdenes por texto
./aris-consola decir "qué es una tupla"
./aris-consola medir          # % de órdenes bien entendidas (frases_reales.txt y frases_nuevas.txt)
./aris-consola aprender       # un ciclo de aprendizaje ahora (normalmente va solo cada hora)
cd core && ~/.local/share/aris/venv/bin/python -m unittest discover -s tests
```

Los datos viven en `~/.local/share/aris/` (base de datos, modelos, entorno
virtual, registros `nucleo.log` y `oido.log`); los libros en `~/ARIS-Biblioteca/`.

## 9. Decisiones abiertas

- Autocompletado: ¿en la terminal, en documentos o en ambos?
- Forma visual: hoy es una ventana con orbe y conversación; ¿la quieres además como orbe flotante siempre visible?
- Nombre: "Silice" es intencional, o debería ser "Silico" (*in silico*).
