# Cerebro de ARIS: lo que falta por hacer

El cerebro (`core/aris/red.py` y `core/aris/cerebro.py`) son tres redes pequeñas en numpy. Sus pesos
están en `datos/cerebro/` y se reentrenan solos cuando cambian sus datos. Esta lista sale de lo que se
midió al construirlo (1 de diciembre de 2026). Está ordenada por lo que más se nota al usarla.

Tras cualquier cambio:

```
cd core && ~/.local/share/aris/venv/bin/python -m unittest discover -s tests
```

Para forzar un reentrenamiento, borra el `.npz` que toque en `datos/cerebro/`.

---

## 1. Red de intenciones (entender órdenes)

Estado: ya no dispara órdenes con frases de charla y ha subido la confianza en las órdenes reales.
Pero aprende de solo ~220 frases de ejemplo.

- [x] **Darle más ejemplos reales** (2 dic 2026, en parte): ~50 ejemplos nuevos sacados de tus `episodios`
      y de los fallos medidos. Sigue siendo lo que más la mejora. Hay que añadir a `EJEMPLOS` en
      `intenciones.py` las formas en que de verdad hablo. Se pueden sacar de la tabla `episodios` de
      `~/.local/share/aris/aris.db`: lo que dije y ARIS no entendió, o entendió mal.
- [x] **Aprender de las dudas de la noche.** Hecho (2 dic 2026): «eso significa…», los «sí» y el repaso
      de dudas van a la tabla `correcciones` y entran al entrenamiento (`aprendizaje.py`).
- [x] **Más frases que NO son órdenes** (2 dic 2026: +50 frases de charla y aporreos de teclado). Hay que ampliar `NO_ORDENES` en `cerebro.py` con frases mías
      de charla que se hayan colado como órdenes. Cada error encontrado es un ejemplo nuevo.
- [x] **Revisar los casos dudosos conocidos** (2 dic 2026): «modo avión» es ya una orden (pide aprobación,
      usa `nmcli`); «jajaja» es charla; los aporreos de teclado entran como galimatías.
  - «pon el modo avión» → la toma como `abrir` y busca un programa llamado «modo avión».
  - «jajaja» y «asdfgh» quedan bien por debajo del umbral, pero apuntan a órdenes raras
    (`volumen/bajar`, `ayuda`). Conviene añadir más galimatías en `galimatias()`.
- [x] **Seguros contra órdenes opuestas** (2 dic 2026): `CON_SEGURO` cubre ya subir/bajar/silenciar,
      aprobar/rechazar, papelera, vaciar papelera, abrir proyecto y código de muestra.
- [x] **Segundo examen** (2 dic 2026): `tests/frases_nuevas.txt`, 50 frases que no se usan para ajustar.
      `./aris-consola medir` da los dos: 100 % en el fijo (ya muy usado para ajustar) y **92 %** en el
      nuevo (lo que de verdad generaliza). No arregles sus fallos copiando la frase.
- [x] **Medir con un conjunto fijo.** Hecho: `core/tests/frases_reales.txt` y `./aris-consola medir`
      (82 % el 2 dic 2026). Cada hora se usa para no aceptar una red que empeore.
- [x] **Entrenamiento en segundo plano** (en parte): el ciclo de cada hora entrena en otro hilo y cambia
      la red al terminar. Enseñar una orden aún reentrena en el momento.

## 2. Etiquetador (sacar el dato de la orden)

Estado: acierta los 8 casos de prueba. Solo cubre las órdenes que están en `HUECOS`.

- [x] **Más órdenes en `HUECOS`** (2 dic 2026): `papelera`, `recordatorio`, `libro_quitar`, `editor_ajuste`,
      `carpeta_trabajo`, `libro_anadir`, `concepto_mapa` y `olvidar`. Cada una con 5–10 frases
      molde.
- [x] **Rellenos reales** (2 dic 2026): `rellenos_reales()` en `cerebro.py`. En `RELLENOS`, usar mis programas instalados (`sistema.aplicaciones()`),
      mis proyectos de `/media/rocko/NAILY/PROYECTOS` y los títulos de mis libros en vez de
      listas fijas. El dato real se parecerá más a lo que aprendió.
- [ ] **Órdenes con dos datos** («crea un proyecto de python llamado tienda»: lenguaje y
      nombre). Hoy solo marca un dato por frase.
- [ ] **Recordatorios.** Separar el «qué» del «cuándo» («recuérdame llamar a Ana en 10 minutos»).

## 3. Redactor (unir frases de los libros)

Estado: es la parte más floja. Acierta el 62 % (no poner nunca conector acierta el 60 %). Por eso
solo actúa con «Por ejemplo» y con «Luego/Después» cuando está segura al 90 %. En lo demás, ARIS
une como antes.

- [ ] **Más libros en español.** Aprende de mis libros, y buena parte de la documentación de
      Python está en inglés. Con más texto en español (apuntes, libros libres) debería mejorar.
- [ ] **Sentido de las frases, de noche.** Darle los vectores del modelo de sentido lo hace
      entender la relación entre frases. En vivo es lento: más de 10 min para 6000 frases en el i5.
      Pero se podría calcular poco a poco en el trabajo nocturno, guardarlo y entrenar con
      ello. Antes de activarlo, medir si sube el acierto.
- [ ] **Reconsiderar «Sin embargo».** Hoy no se usa porque acierta solo un 26–42 %. Se puede
      reactivar si con más datos o con el sentido supera el 65 %. Basta con añadirlo a
      `CONFIANZA` en `cerebro.py`.
- [x] **Fallo visto en una prueba** (arreglado 2 dic 2026): puso «Después, en Git, es simplemente el apuntador…»,
      donde «Después» no pegaba. Hay que revisar que no se ponga un conector de secuencia si la
      frase ya empieza con un complemento («En Git, …»).

## 4. Cosas generales

- [x] **Fallos que quedaban en `frases_reales.txt`** (arreglados 2 dic 2026, 16 de 90): «no se dónde está mi currículum»,
      «acuérdate de que…», «toma nota de que…», «chao aris» (→ saludo), «cállame la pc» (→ callar),
      «por qué no me compila esto» (→ libros). Casi todos se arreglan con ejemplos o gramática.
- [x] **Usuario real** (2 dic 2026): `habilidades/persona.py`. «me llamo…», «llámame…», «cómo me llamo»;
      saluda y se despide con tu trato.

- [ ] **Probar en la ARIS de verdad.** Hasta ahora solo se ha probado con el núcleo y una
      copia de la base. Falta abrir la ventana y usarla con voz, y comprobar que el primer
      arranque (~10 s más mientras entrena) no da problemas.
- [x] **Medir la RAM** (2 dic 2026): el núcleo ocupa **~650 MB**. Las redes, unos 50 MB. El grueso es
      el sentido: **~280 MB solo el tokenizador** (`tokenizer.json`, vocabulario de 250 000 piezas en la
      librería `tokenizers`) y ~150 MB el modelo ONNX. Con la ventana, la voz y el oído puede pasar de 1 GB.
- [ ] **Bajar la RAM del tokenizador.** Opciones: usar `sentencepiece` con el `.model` original (unos
      5 MB en memoria) o recortar el vocabulario a las piezas que salen en español y en tus libros.
      Medir que los vectores no cambian antes de activarlo.
- [ ] **Quedan en el examen nuevo:** «baja la música que es muy tarde», «dónde quedó el pdf…»,
      «cuántas preguntas he acertado», «estoy agotado». Arreglarlos con ejemplos parecidos, no iguales.
- [x] **Registro de errores para aprender.** Hecho: «no, eso no» tras una orden entendida por parecido la
      apunta como duda; si no protestas, cuenta como acierto (confirmación implícita).
- [ ] **Borrar la copia de seguridad** `~/.local/share/aris/aris.db.antes-de-revertir` cuando
      ya no haga falta (es de cuando se quitó el modelo Qwen).

## 5. Lo que no conviene esperar

Estas redes **deciden**, no **escriben**: entienden qué quieres, sacan el dato y eligen cómo
unir frases de los libros. Para que ARIS redacte texto propio haría falta un modelo de lenguaje.
Ya se probó uno pequeño (Qwen 0,5B) y se quitó porque empeoraba la experiencia en este equipo.
