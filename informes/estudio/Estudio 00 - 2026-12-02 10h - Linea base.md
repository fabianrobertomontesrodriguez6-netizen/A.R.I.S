# Estudio 00 — Línea base (2 dic 2026, 10:25)

**Qué es esto:** la primera medición de ARIS **abierta de verdad**: con la ventana, la voz y el micrófono, como
cuando le das doble clic. A partir de aquí, cada hora la guío, la mejoro y la vuelvo a medir. Así verás si va
a mejor o a peor.

---

## 1. ¿Cuántos parámetros tiene ARIS?

| Pieza | Parámetros | Qué hace | ¿La entrenamos aquí? |
|---|---:|---|---|
| Sentido (MiniLM-L12, ONNX) | 117.589.382 | Entender el significado de las frases | No, viene hecha |
| Voz (Piper, sharvard) | 19.033.291 | Hablar | No, viene hecha |
| Oído (Vosk, español pequeño) | ~4.000.000 (estimado) | Pasar tu voz a texto | No, viene hecha |
| Red de intenciones | 3.157.028 | Decidir qué orden le das | **Sí** |
| Red redactora | 3.149.319 | Unir frases de los libros con conectores | **Sí** |
| Red etiquetadora | 2.099.459 | Sacar el dato de la orden («abre **firefox**») | **Sí** |
| Red lineal (sobre el sentido) | 23.100 | Tercer voto para entender paráfrasis | **Sí** |
| **Total** | **~149 millones** | | **~8,4 millones propios** |

Para comparar: un modelo de IA en la nube como los grandes de hoy tiene cientos de miles de millones de
parámetros, unas mil o diez mil veces más. ARIS no compite en tamaño. Su fuerza es hacer cosas concretas en
tu PC, rápido y sin internet.

*Cómo lo conté:* los modelos ONNX y las redes de ARIS, sumando sus pesos uno a uno. El oído, por el tamaño
de su archivo, porque su formato (Kaldi) no deja contarlos.

---

## 2. CPU y RAM con ARIS abierta y en reposo

| Proceso | RAM | CPU en reposo |
|---|---:|---:|
| Núcleo (el cerebro) | 590 MB → **658 MB** tras responder preguntas de libros | 0 % |
| Ventana | 243 MB | 7,8 % |
| Voz (Piper) | 211 MB | 0 % |
| Oído (micrófono, Vosk) | 165 MB | 13,5 % (escucha siempre) |
| **Total ARIS** | **~1,28 GB** | ~21 % de un núcleo |
| Equipo | 4,5 GB libres de 7,6 | carga 1,2 |

**Conclusión:** ARIS gasta **~1,3 GB**, por encima del objetivo de 1 GB. El mayor gasto es el modelo de
sentido dentro del núcleo, sobre todo su tokenizador (~280 MB). El oído gasta CPU siempre, porque está
atento a «ARIS».

---

## 3. Rapidez (frases enviadas a la ARIS abierta)

| Frase | Tiempo | |
|---|---:|---|
| hola, qué hora es, cómo está el sistema, qué tengo hoy, qué libros tienes | 0,00–0,01 s | Instantáneo |
| hazme un hola mundo en python, cómo me llamo, gracias | 0,01 s | Instantáneo |
| quién fue alan turing (Wikipedia sin conexión) | 0,4 s | Bien |
| **qué es una tupla** | **4,6 s** | Lento |
| **qué es una lista en python**, **¿y las tuplas?** | **3,7 s** | Lento |
| **cómo creo una rama en git**, **cómo hago un commit** | **2,2–2,3 s** | Lento |
| haz un video sobre los diccionarios (preparar el guion) | 7,6 s | Aceptable para un guion |

**Conclusión:** las órdenes son instantáneas. **Las preguntas a los libros tardan entre 2 y 5 segundos**, y
el objetivo es menos de 1. Es lo que más se nota al usarla.

---

## 4. Comprensión

- Examen fijo: **90/90 (100 %)**. Ya está muy usado para ajustar; sirve para no ir a peor.
- **Examen de frases nuevas: 45/50 (90 %)**, el número honesto. Falla «quiero escuchar música en spotify»,
  «baja la música que es muy tarde», «el disco está lleno», «cuántas preguntas he acertado» y «estoy agotado».

---

## 5. Conversación real con ARIS (22 frases seguidas)

**Lo que fue bien:** saludo, tu nombre y trato («De nada, Señor»), la ayuda, las plantillas de código con
seguimiento («hazme una función en php» → «¿y en javascript?»), Wikipedia, el volumen, los recordatorios,
«qué tengo hoy», la charla.

**Lo que fue mal:**
1. **«¿Qué proyectos tengo?» → «Aún no sé dónde están tus proyectos».** Moviste la carpeta a
   `MAMA-FABIAN/PROYECTOS` a las 9:29 y ARIS no se da cuenta: debería decirte que la carpeta ya no está y
   buscarla.
2. **«¿Y las tuplas?»** (tras «qué es una lista»): responde con detalles de tipado en vez de qué es una tupla,
   porque busca «tuplas» en plural.
3. **«Cómo hago un commit en git»:** empieza por `commit.template` y cherry-pick. La frase buena («unos
   pocos git add… seguidos de un git commit») sale la tercera.
4. **«Dame un ejemplo»** suelta el pasaje en bruto, con la cabecera del PDF («98 CHAPTER 8. LISTAS»).
5. **«Qué es una lista en python»:** la segunda frase (listas por comprensión, `stripped_list`) no ayuda.
6. **No sabe borrar un recordatorio.**

---

## 6. Cosas que mi prueba cambió de verdad (para que lo sepas)

- **Volumen al 40 %**: se lo pedí a ARIS en la conversación y lo hizo. No sé a cuánto lo tenías.
- **Recordatorio «revisar el informe» a las 12:25**: lo creó la prueba. **Lo borré** directamente de la base de
  datos para que no te saltara, porque ARIS no sabe borrarlos (punto 6).
- **Tu nombre y trato** («Fabián», «Señor»): se los di como tú le pediste antes. Ahora te saluda así.
- **Guion de los diccionarios:** se rehízo al pedir el video, ya con la frase corregida. El MP4 de `~/Videos`
  no cambió.
- A partir de ahora, la herramienta de medición **solo usa frases que no cambian nada**.

---

## 7. Plan para las próximas horas

En orden: carpeta de proyectos movida → plurales → «dame un ejemplo» limpio → rapidez de los libros →
commit → borrar recordatorios → **datos de GitHub (MASSIVE)** → **habilidades de asistentes libres** →
**más plantillas de código** → **que lea tus repositorios** → RAM. El plan vivo está en
`A.R.I.S/informes/estudio/plan.md`.
