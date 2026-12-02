# Informe 01 — Recuperación tras el apagón y mejoras del cerebro de ARIS

**Fecha:** 2 de diciembre de 2026
**Lo que pediste:** «retoma la sesión que se fue la luz» y luego «haz las cosas de CEREBRO-PENDIENTE para que
ARIS tenga una buena base y no sea un asistente que habla como niño de 2 años».
**Estado al terminar:** las 95 pruebas pasan. Falta probarlo con la ventana y la voz.

---

## 1. Tras el apagón

**Qué hice:** revisé que el corte no hubiera dañado nada. El disco NAILY es NTFS, y un corte puede dejar
archivos a medio escribir.

| Comprobación | Resultado |
|---|---|
| Código Python (compila todo) | Bien |
| Base de datos `aris.db` (`integrity_check`) | Bien |
| Caché del sentido `sentido.db` | Bien |
| Pesos del cerebro (`datos/cerebro/*.npz`) | Bien; el del redactor estaba en un formato antiguo |

**Qué arreglé:** reentrené el redactor (7 segundos) para que ARIS no lo hiciera al arrancar. Acierta lo mismo
que antes (62 %).

**Qué quedó sin hacer:** la prueba de los videos con tu voz clonada. El reinicio borró la carpeta
temporal y con ella el script de esa prueba. No la repetí porque tarda unos 5 minutos al máximo de CPU.

---

## 2. Cómo encontré los problemas

En vez de adivinar, leí **lo que de verdad le dijiste a ARIS** (las 150 líneas de la tabla `episodios`) y lo
repetí con una «sonda»: una copia de tu base de datos y un sistema falso que no abre programas. Fallos que
salieron:

| Le dijiste | ARIS hacía | Por qué estaba mal |
|---|---|---|
| «Dime que sabes de Python» | Empezaba un examen | Lo confundía con la orden enseñada «repasa python» |
| «Dime 3 tipos de arquitectura de python» (durante el examen) | «No. Era anotación de variable» | En un examen, **cualquier** frase contaba como respuesta |
| «crea uno» → «dimelo aqui en chat» | Creaba un proyecto llamado `dimelo_aqui_en_chat` | Cuando esperaba un dato, aceptaba cualquier frase |
| «Me llamo Fabian recuérdalo», «llámame Senior o Mister» | «No te entendí» | No existía ninguna habilidad para tu nombre |
| «en formato 12 horas» | «No te entendí» | No existía |
| «Hazme un hola mundo con python» | Pregunta de examen | No sabía escribir código de muestra |
| «chao aris» | Te saludaba | «chao» no estaba en la despedida |
| «cómo te sientes hoy» | Leía un trozo de Pro Git | Lo tomaba como pregunta para los libros |
| «te debo una» | Se presentaba | — |
| Cualquier cosa no entendida | Siempre la misma frase robótica | Esto es lo que más sonaba a «niño de 2 años» |

---

## 3. Qué cambié y por qué

### 3.1 Conversación (`nucleo.py`)
- **Salir del examen:** si en mitad de un repaso empiezas con «dime…», «hazme…», «pon…» (3 palabras o más),
  deja la pregunta sin nota y atiende lo nuevo. *Por qué:* lo largo y empezado por una orden casi nunca es
  la respuesta a «¿qué es esto?».
- **No tomar una frase como dato:** cuando pregunta «¿Cómo se llama el proyecto?», no acepta frases largas
  ni réplicas («dímelo aquí», «no sé», «elige tú»). Responde: «Eso no me sirve como respuesta, así que lo
  dejo…».
- **Cuando no entiende:** varía la frase. Si sospecha la orden, la propone: «¿Querías decir el
  volumen? Dímelo así: …». No propone nada si la red cree que no era una orden, como en «asdfgh».

### 3.2 Habilidades nuevas
- **`persona.py` — tu nombre y trato.** «Mi nombre es Fabián, pero dime Señor o Mr» guarda tu nombre y el trato.
  Convierte «Senior» en «Señor» y «Mr» en «Mister». Usa el trato al saludar, agradecer y despedirse,
  no en cada frase, para no resultar empalagosa. También entiende «cómo me llamo».
- **`plantillas.py` — código de muestra.** Hola mundo, for, while, if, función, clase y leer del teclado en
  Python, C, C++, C#, PHP, JavaScript, Java y Bash. *Por qué plantillas fijas:* sin LLM no puede escribir
  código nuevo sin riesgo de inventarlo mal. Las escribí a mano y son correctas. Sigue el hilo: «¿y en
  python?», «¿y un while?».
- **Hora en 12 horas:** «en formato 12 horas» → «Son las 9:13 de la mañana». Lo recuerda.
- **Modo avión:** «pon/quita el modo avión», con `nmcli`. Es **nivel rojo** (toca la red), así que pide tu
  aprobación.
- **«Borra el proyecto que creaste»:** busca la carpeta del último proyecto que creó ARIS. Siempre pide
  aprobación. Ahora también puede mandar a la papelera cosas de tu carpeta de proyectos, no solo de `~`.
- **Más charla:** risa («jajaja»), ánimo («estoy muy cansado»), «cómo te sientes», «qué tal tu día», «te
  debo una», «chao».

### 3.3 Gramática y ejemplos (`intenciones.py`, `cerebro.py`)
- Patrones nuevos para frases dichas como queja o de forma indirecta: «no sé dónde está mi currículum» →
  buscar, «está muy fuerte la música» → bajar, «cállame la pc» → silenciar el equipo, «acuérdate de que…» →
  anotar, «por qué no me compila esto» → revisar código, «dilo otra vez» → repetir.
- Unos 50 ejemplos nuevos de órdenes y otras 50 frases que **no** son órdenes (charla, el apagón, «el internet
  va lento»…). Más aporreos de teclado («asdf», «qwer») como galimatías.
- Quité «me llamo carlos» de las frases que no son órdenes, porque ahora sí lo son.

### 3.4 Seguros contra órdenes opuestas (`CON_SEGURO` en `cerebro.py`)
El modelo de sentido confunde órdenes opuestas porque significan casi lo mismo. Ahora cada una necesita su
palabra en la frase:

| Orden | Necesita algo como |
|---|---|
| Subir volumen | sube, aumenta, más alto, no se oye |
| Bajar volumen | baja, menos, muy fuerte, molesta |
| Aprobar / rechazar | aprueba, adelante / rechaza, cancela |
| Papelera / vaciar papelera | borra, elimina, tira / papelera, basura |
| Abrir proyecto | abre, trabajemos, sigue, retoma… («ayer terminé el proyecto» ya no lo abre) |
| Código de muestra | hola mundo, bucle, función, clase… («el código ya funciona» ya no lo dispara) |

También corregí una regla del cerebro: cuando el clasificador dudaba entre dos órdenes **ambas muy
improbables**, la red desempataba y ARIS quedaba con un 84 % de confianza. Así «la 2» acababa en «vaciar la
papelera». Ahora solo desempata si al menos una de las dos es razonable.

### 3.5 Etiquetador (saca el dato de la orden)
- 8 órdenes más: papelera, recordatorio, olvidar libro, editor, carpeta de trabajo, añadir libro, mapa de
  conceptos y olvidar orden.
- Aprende con **tus** programas instalados, tus proyectos y los títulos de tus libros, no con listas
  inventadas. Ejemplos: «bórrame el borrador viejo» → «el borrador viejo»; «quiero programar con neovim» →
  «neovim».

### 3.6 Respuestas desde los libros (`habilidades/libros.py`, `cerebro.py`)
- La respuesta **no empieza** por un trozo cortado («commit harás que…»), ni por una frase que remite a algo
  no dicho («Esto básicamente…»), ni por una sin sujeto («En Git, es simplemente…»).
- No mezcla código suelto en mitad de la explicación.
- No pega la entrada de glosario de otro término («tupla nombrada: …» al explicar «tupla»).
- «¿Y en PHP?»: antes buscaba «index.php» porque PHP no estaba en la lista de lenguajes. Ahora, si tus libros
  no hablan de ese tema en ese lenguaje, lo dice: «En tus libros no hay nada de tupla en PHP; esto es lo que
  dicen en general».
- El redactor ya no pone «Después,» delante de una frase que empieza con «En Git, …». Era un fallo
  apuntado en `CEREBRO-PENDIENTE.md`.

---

## 4. Cómo lo medí

| Examen | Antes | Después |
|---|---|---|
| `tests/frases_reales.txt` (90 frases) | 80 % | 100 % |
| `tests/frases_nuevas.txt` (50 frases **nuevas**) | — | **92 %** |

**Ojo con el 100 %:** usé esas 90 frases para encontrar y arreglar fallos, así que ARIS ya las «ha
estudiado». Por eso creé un **segundo examen** con 50 frases que no uso para ajustar nada. Su 92 % es el
número honesto, lo que pasará con frases tuyas nuevas. Una excepción, para que lo sepas: el seguro de
«abrir proyecto» lo añadí después de ver fallar una frase de ese examen. Es una regla general, no la frase
copiada, pero esa frase ya no cuenta como limpia.

Siguen fallando en el examen nuevo: «baja la música que es muy tarde», «dónde quedó el pdf del examen»,
«cuántas preguntas he acertado» y «estoy agotado». Los dejé a propósito para no falsear el examen.

Pruebas automáticas: **95 de 95 pasan**, de ellas 17 nuevas en `tests/test_persona.py`.

---

## 5. Errores míos durante el trabajo (para que lo sepas)

- **Creé una carpeta de verdad sin querer.** La sonda tenía un sistema falso para programas, pero no para
  crear proyectos. Al repetir «dímelo aquí en chat» se creó `/media/rocko/NAILY/PROYECTOS/dimelo_aqui_en_chat`.
  La miré (solo tenía la plantilla que crea ARIS) y la borré. Desde entonces la sonda usa una carpeta temporal.
- **Tres pruebas que fallaron por mis cambios**, ya corregidas:
  1. Un ejemplo mío («ya no necesito el navegador» = cerrar) hacía que «no necesito el navegador» cerrara el
     navegador. Lo quité.
  2. El filtro de «trozos cortados» descartaba entradas de glosario que empiezan en minúscula
     («repositorio: El almacén…»). Ahora quedan exentas.
  3. El aviso de «no hay nada en ese lenguaje» no miraba el título del libro («Curso de Git»). Ahora sí.

---

## 6. Lo que queda pendiente

- **Probarlo con la ventana y la voz.** Todo se probó con el núcleo. El primer arranque tardará unos segundos
  más porque reentrena las redes.
- **RAM:** el núcleo ocupa **~650 MB**. El grueso es el tokenizador del modelo de sentido (~280 MB por sí
  solo). Con la ventana, la voz y el oído podría pasar de 1 GB. Propuesta en `CEREBRO-PENDIENTE.md`: usar
  `sentencepiece` o recortar el vocabulario, comprobando antes que los vectores no cambian.
- **Prueba de tu voz clonada** para los videos, cortada por el apagón.
- **Voz de tu mujer para ARIS:** posible **con su permiso**. Para videos funciona ya. Para la voz en directo
  habría que entrenar una voz Piper con grabaciones suyas, una vez en un equipo con tarjeta gráfica.
- Del `CEREBRO-PENDIENTE.md` siguen abiertos: órdenes con dos datos («proyecto de python llamado tienda»),
  separar el «qué» del «cuándo» en recordatorios y mejorar el redactor con más libros en español.

## 7. Archivos tocados

| Archivo | Cambio |
|---|---|
| `core/aris/nucleo.py` | Salir del examen, filtro de datos, respuestas al no entender, etiquetador con tus datos |
| `core/aris/intenciones.py` | Patrones y ejemplos nuevos |
| `core/aris/cerebro.py` | No-órdenes, galimatías, seguros, regla de desempate, `HUECOS`, rellenos reales, redactor |
| `core/aris/habilidades/persona.py` | **Nuevo**: nombre y trato |
| `core/aris/habilidades/plantillas.py` | **Nuevo**: código de muestra |
| `core/aris/habilidades/basicas.py` | Saludo, charla, hora en 12 h |
| `core/aris/habilidades/equipo.py` | Modo avión |
| `core/aris/habilidades/archivos.py` | «El proyecto que creaste», papelera en tu carpeta de proyectos |
| `core/aris/habilidades/libros.py` | Calidad de las respuestas, aviso de lenguaje |
| `core/aris/habilidades/conversacion.py` | Seguimiento del código de muestra |
| `core/aris/memoria.py` | `ultima_reversa()` |
| `core/aris/aprendizaje.py`, `core/aris/__main__.py` | Segundo examen en `medir` |
| `core/tests/test_persona.py`, `core/tests/frases_nuevas.txt` | **Nuevos** |
| `datos/cerebro/*.npz` | Redes reentrenadas |
| `PROYECTO.md`, `CEREBRO-PENDIENTE.md` | Documentación al día |
