# Informe 05 — Borrar y clasificar correos, y tareas sin terminar

**Fecha:** 2 de diciembre de 2026, 13:00
**Lo que pediste:** «enséñale a borrar correos, a clasificarlos según la importancia que le dé, y a dejar un registro
interno en su memoria de tareas pendientes o en ejecución que no se terminaron, por si quiero retomarlas o no».
**Estado al terminar:** las tres cosas hechas y **probadas hablándole a la ARIS abierta con tu Gmail real**.
**No se ha borrado ningún correo tuyo:** en las pruebas, todas las peticiones de borrado las rechacé.

---

## 1. Lo que ARIS sabe hacer ahora

### Clasificar tus correos por importancia

| Le dices | ARIS hace |
|---|---|
| «Clasifica mis correos», «ordena el correo por importancia» | Tus 40 correos sin leer más recientes en tres grupos: **importantes, normales y poco importantes**, numerados y con el **motivo** de cada uno |
| «¿Tengo algún correo importante?», «¿qué correos son importantes?» | Solo los importantes |
| «¿Qué correos puedo borrar?» | Solo los poco importantes |
| «¿Tengo correos nuevos?» | Como antes, y marca con ★ los importantes |

**Cómo decide** (sin LLM, con reglas que te puede explicar):
- Suma si el asunto suena importante (seguridad, contraseña, verificación, factura, cita, reunión, entrevista,
  examen, contrato, plazo, «nuevo dispositivo»…), si lo escribe una persona o si sigue una conversación («Re:»).
- Resta si es un **envío masivo** (los boletines, la publicidad y las notificaciones de redes llevan la marca
  `List-Unsubscribe`), si lo manda un sistema automático (no-reply, newsletter, info…) o si parece publicidad
  (oferta, descuento, %…).
- **Por encima de todo, la importancia que tú le das:**

| Le dices | ARIS aprende |
|---|---|
| «Los correos del banco son importantes» | Desde ya, todo lo del banco va arriba |
| «Los correos de Amazon no me importan» (o «son publicidad», «me dan igual») | Van a poco importantes |
| «Marca el correo 3 como importante» / «el 3 no es importante» | Aprende el remitente de ese correo |
| «Los correos de X son normales» | Quita la regla y vuelve a decidir sola |

Los avisos automáticos también lo usan: «**Correo importante** de Google: "Security alert"».

### Borrar correos (siempre con tu aprobación)

| Le dices | ARIS prepara |
|---|---|
| «Borra el correo 2», «borra el 1 y el 3», «borra el último correo» | Esos (los números de la última lista que te enseñó) |
| «Borra los correos de Amazon», «borra el correo de Juan» | Todos los de Amazon / el último de Juan |
| «Borra los correos poco importantes», «limpia mi bandeja de entrada» | Los poco importantes de los que acaba de clasificar |

Siempre responde «Necesito tu aprobación para mandar a la papelera de tu correo N correos:» con la lista en
pantalla (en voz solo dice cuántos), y **no toca nada hasta que digas «aprueba N»**. «Rechaza N» lo descarta.

**Seguridad:**
- **Nunca borra para siempre:** los mueve a la Papelera de Gmail, que los guarda unos 30 días por si te
  arrepientes. Si no encuentra la papelera de tu servidor, no borra nada.
- **Comprueba antes de mover** que cada número sigue siendo el mismo correo (mismo remitente y asunto). Si algo
  cambió entre que lo pidió y lo apruebas, ese no lo toca.
- Para leer y clasificar, el buzón sigue abriéndose en **solo lectura**. Solo al mover a la papelera aprobada
  se abre para escribir. Sigue sin enviar nada ni marcar nada como leído.

### Registro de tareas sin terminar

ARIS apunta en su memoria (tabla nueva `tareas`) cada trabajo que empieza y cómo acaba. Guarda como **sin
terminar**:
- **Interrumpidas:** lo que estaba haciendo cuando se cerró ARIS o se fue la luz (un video, un entrenamiento,
  leer un libro…). Al abrirse otra vez lo detecta sola.
- **Fallidas:** lo que se rompió a mitad (por ejemplo, sin internet), con el error.
- **A medias:** le pediste algo, te preguntó un dato («¿Qué abro?») y no se lo diste.
- **En marcha:** lo que está haciendo ahora mismo en segundo plano.

| Le dices | ARIS hace |
|---|---|
| «¿Qué quedó pendiente?», «¿en qué nos quedamos?», «¿qué tareas quedaron a medias?» | Lista lo que espera tu aprobación y las tareas sin terminar, numeradas |
| «Retoma la tarea 2» | La vuelve a hacer (si era a medias, te vuelve a preguntar el dato; si necesita aprobación, la pide otra vez) |
| «Descarta la tarea 1», «olvida todas las tareas» | No las vuelve a sacar |
| «Hola» | Si quedó algo: «Quedaron 2 tareas sin terminar (di "qué quedó pendiente")» |

Las respuestas que solo explican algo («no existe ese archivo») no cuentan como tareas, y lo de hace más de 14
días deja de salir.

---

## 2. Cómo lo probé

**Hablándole a la ARIS abierta** con `conversar.py` en modo privado (veo remitentes y asuntos, nunca el texto de
tus correos). Frases dichas (conversaciones `conversacion-correo-3.txt` y `-4.txt`):

| Le dije | Resultado |
|---|---|
| «clasifica mis correos» | 40 correos: 3 importantes (los dos «Security alert» de Google y «confirma tu nuevo dispositivo» de LinkedIn), 1 normal y 36 poco importantes (alertas de empleo, invitaciones de LinkedIn, Academia…). 0,9 s |
| «¿tengo algún correo importante?» / «qué correos puedo borrar» | Bien, cada grupo por separado |
| «borra los correos poco importantes» → «rechaza» | Pidió aprobación para los 36 con la lista; rechazado, nada movido |
| «borra el correo 2» → «rechaza» | Pidió aprobación para 1; rechazado |
| «los correos de google son importantes» → «qué correos son importantes» → «…son normales» | Aprendió («me lo enseñaste tú») y luego quité la regla |
| «abre» → «qué hora es» → «qué tareas quedaron a medias» → «retoma la tarea 1» → «no» | La apuntó como a medias, la retomó volviendo a preguntar «¿Qué abro?», y con «no» la descartó |

El borrado de verdad (mover a la papelera) lo probé con un **servidor de correo falso** que hace de Gmail, porque
en el tuyo no quería borrar nada sin que lo decidas tú.

**Pruebas automáticas:** pasan las **171** (eran 140; 31 nuevas: 11 de correo, que se pasan en dos montajes distintos, y 9 de tareas).
Comprueban, entre otras cosas, que sin aprobación no se mueve nada, que rechazar no toca nada, que nunca se usa
el borrado definitivo, que si el número cambió no se borra, que sin papelera no se borra y que la lectura sigue en
solo lectura.

**Comprensión (`./aris-consola medir`):** con la red guardada, examen fijo **99 %** (89/90) y frases nuevas
**84 %** (42/50). Como cambiar un solo ejemplo baraja toda la red, lo comparé con honestidad: misma red entrenada
**con y sin** lo nuevo, con 4 semillas distintas:

| | Sin lo nuevo (media) | Con lo nuevo (media) |
|---|---|---|
| Examen fijo (90) | 86,5 | 87,5 |
| Frases nuevas (50) | 44,0 (88 %) | 42,75 (85,5 %) |

O sea: el fijo sube un poco y **el de frases nuevas baja unos 2,5 puntos** de media (3 de las 4 semillas bajan).
Los fallos nuevos no tienen que ver con el correo («el disco está lleno», «dime mi nombre»); es el reajuste de la
red. Lo dejo apuntado en el plan para vigilarlo en las rondas, sin arreglarlo copiando frases del examen.

---

## 3. Lo que arreglé por el camino

La primera prueba con tu correo real destapó cuatro fallos, que arreglé y volví a probar hablándole:
1. «Se ha creado tu **alerta de empleo**» salía como importante: la palabra «alerta» iba sola. Ahora cuenta
   «alerta de seguridad», «actividad sospechosa», «nuevo dispositivo»…
2. «Confirma tu nuevo dispositivo» quedaba como normal; ahora es importante (es un aviso de seguridad).
3. Clasificaba 40 correos, pero «borra los poco importantes» miraba 50 y proponía 40 en vez de los 36 que te
   enseñó. Ahora usa los mismos.
4. La petición de aprobación con una lista larga se habría leído entera en voz alta, y «rechaza» repetía toda la
   lista. Ahora en voz dice solo cuántos, y «rechaza» contesta en una línea.

Y uno visto en **tu uso real** de las 12:32: cuando ya estaba entrenándose, «Ya me estoy entrenando» quedaba
apuntado como tarea hecha. Ya no.

## 4. Errores míos

- Con la primera versión, «sigue con la lectura» empezó a entenderse como «retomar tarea» (un ejemplo mío decía
  «sigue con la tarea 2»). Lo cazó el examen fijo; lo arreglé exigiendo la palabra «tarea» o «retoma/reanuda».
- Al principio ARIS se marcaba como «interrumpidas» sus propias tareas en marcha si se creaba otro núcleo en el
  mismo proceso. Lo cazó una prueba.

## 5. Lo que vi de tu uso (para el plan)

A las 12:32 le preguntaste «cómo te pongo a entrenar» y **se puso a entrenar** (tomó la pregunta como la orden), y
«dime los comandos que puedo usar contigo» no lo entendió. Lo apunté como lo primero del plan del estudio.
Mientras tanto: la orden es **«entrénate»**, y la lista de órdenes sale con **«ayuda»**.

---

## 6. Qué cambió de verdad en tu equipo

- **Gmail: nada.** Ningún correo movido ni borrado.
- **Base de datos de ARIS:** antes de tocarla comprobé que estaba sana e hice copia:
  `~/.local/share/aris/aris.db.antes-de-tareas-y-papelera` (42 MB; bórrala cuando veas que todo va bien). Tablas
  nuevas `tareas` y `correo_reglas`. La copia local de cabeceras de correo se vació una vez para guardar la marca
  de envío masivo y se volvió a llenar sola (sin avisarte de lo antiguo).
- **Rastro de las pruebas:** tres peticiones de borrado rechazadas (aprobaciones 1–3) y la regla «google» puesta
  y quitada. No queda ninguna regla.
- **La red de intenciones** se reentrenó con los ejemplos nuevos (`datos/cerebro/intenciones.npz`).
- **La ventana de ARIS:** estaba cerrada; la abrí y la reinicié dos veces para cargar el código nuevo. Está abierta.

## 7. Lo que queda

- Si quieres que ARIS borre de verdad, pruébalo tú: «clasifica mis correos», «borra el correo N» y «aprueba N».
  Mira luego la Papelera de Gmail.
- Si ves que clasifica mal a alguien, enséñaselo: «los correos de LinkedIn son importantes» (por ejemplo, si
  estás buscando trabajo y quieres ver las alertas de empleo arriba).
- Vigilar el examen de frases nuevas (85,5 % de media) en las rondas horarias.
- Siguen pendientes de la lista anterior: el informe de las 15 skills (pasa a ser el **06**) y rehacer el video
  de las tuplas.

## 8. Archivos tocados

| Archivo | Cambio |
|---|---|
| `core/aris/correo.py` | Importancia (`importancia`, `es_masivo`), reglas que enseñas, `a_papelera` (mover a la papelera comprobando cada correo), cabeceras `List-Unsubscribe`/`List-Id`/`Precedence` |
| `core/aris/habilidades/correo.py` | Órdenes nuevas: `correo_importancia`, `correo_regla`, `correo_borrar` (con aprobación); ★ en la lista; avisos «Correo importante» |
| `core/aris/habilidades/tareas.py` | **Nuevo:** «qué quedó pendiente», «retoma la tarea N», «descarta la tarea N»; aviso en el saludo |
| `core/aris/memoria.py` | Tabla `tareas` y sus funciones; al arrancar marca lo interrumpido |
| `core/aris/nucleo.py` | Apunta cada tarea al ejecutarla y cómo acaba; tareas a medias al preguntar un dato; aprobaciones largas, cortas en voz |
| `core/aris/habilidades/__init__.py` | `seguir_en_fondo`: para trabajos que siguen en otro hilo |
| `core/aris/videos.py`, `habilidades/videos.py`, `habilidades/basicas.py`, `habilidades/libros.py` | Videos, entrenamientos y libros cierran su tarea al terminar |
| `core/aris/intenciones.py` | Frases nuevas y ejemplos para entrenar |
| `core/aris/cerebro.py` | Seguros: borrar correo exige verbo y «correo»; retomar exige «tarea»/«retoma» |
| `core/tests/test_correo.py`, `core/tests/test_tareas.py` (nuevo), `core/tests/test_nucleo.py` | Pruebas |
| `PROYECTO.md`, `CLAUDE.md`, `informes/estudio/plan.md` | Documentación, estado y plan |
