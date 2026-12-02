# Informe 02 — SHORTS dentro de ARIS y videos listos en ~/Videos

**Fecha:** 2 de diciembre de 2026
**Lo que pediste:** «que ARIS tenga dentro esta carpeta /home/rocko/Desktop/SHORTS y use lo que está dentro
para crear videos y me los deje listos en /home/rocko/Videos con nombre del video y genere un txt con
descripción y #».
**Estado al terminar:** hecho y probado con un video real con tu voz clonada. Falta una cosa que tienes que
decidir tú: **borrar la copia vieja del escritorio** (punto 6).

---

## 1. Resultado

En `/home/rocko/Videos` ya hay un video hecho por ARIS con el sistema nuevo:

| Archivo | Qué es |
|---|---|
| `Los diccionarios en 30 segundos.mp4` | 27 s, vertical 1080×1920, **con tu voz clonada**, música y subtítulos |
| `Los diccionarios en 30 segundos.txt` | Descripción, créditos del libro y hashtags, para copiar y pegar al publicar |

Contenido del `.txt`:

```
Los diccionarios en 30 segundos

¿Sabes qué son los diccionarios? Un diccionario es como una lista, pero más general. Los diccionarios
ordenados son como los diccionarios normales, pero tienen algunas capacidades adicionales…

📚 Fuente: «Python para todos», de Charles Severance (CC BY-NC-SA 3.0).

👉 Guárdalo para cuando lo necesites y sígueme para más.

#python #diccionarios #listas #programacion #aprendeaprogramar #codigo #programador #tecnologia #shorts #reels #tiktok
```

Esta prueba también cierra lo que dejó pendiente el apagón: **la voz clonada funciona sin internet**.
Tardó 24 minutos en total, sobre todo en grabar tu voz (unos 4 minutos por escena en el i5).

---

## 2. Cómo quedó SHORTS dentro de ARIS

**El problema:** SHORTS ocupa 2,8 GB, y casi todo son programas: Remotion (`node_modules`) y los entornos de
Python de la voz clonada. Son miles de archivos pequeños. En el disco NAILY (NTFS) irían lentos, y tus notas
decían que los entornos de Python ya fallaron ahí.

**La solución:** separar el contenido de los programas.

| Qué | Dónde | Tamaño |
|---|---|---|
| Contenido: código de los videos, guiones, música, tu voz de referencia, tomas grabadas | `A.R.I.S/SHORTS` | 33 MB |
| Programas: `node_modules`, `.venv-tools`, `voz/.venv` | `~/.local/share/aris/shorts` (disco rápido) | 2,7 GB |

Dentro de `A.R.I.S/SHORTS` hay enlaces a los programas, así que para Remotion y para la voz todo sigue en su
sitio. Es el mismo arreglo que ya usaba ARIS con su propio entorno de Python.

**Comprobado antes de usarlo:** la voz clonada (Chatterbox) carga, Remotion encuentra las 5 composiciones
(Short3–Short6 y ShortAris) y el video completo sale bien.

**Una corrección a tus notas:** `PROYECTO.md` decía que NAILY no conserva los enlaces simbólicos. Lo probé y
**sí los conserva**. Lo que no guarda son los permisos (todo sale con permisos completos). Corregí la nota.

---

## 3. Qué hace ARIS ahora al terminar un video

1. Renderiza el video en `SHORTS/out/`, como antes.
2. **Lo copia a `~/Videos`** con el nombre del video, que es el título de su escena de apertura. Quita los
   caracteres que no valen en un nombre de archivo.
3. **Escribe al lado un `.txt`** con:
   - **Título.**
   - **De qué va:** lo que dice el video, con puntos y comas (los subtítulos no los llevan), hasta unos 320
     caracteres. Quita lo que no aporta fuera del video, como «te lo explico en treinta segundos».
   - **Créditos:** si el guion sale de Pro Git, Python para todos o la documentación de Python, pone autor y
     licencia. Esas licencias **obligan a citar la fuente**.
   - **Llamada a seguir.**
   - **Hashtags:** hasta 15. Primero los del lenguaje y el tema que aparecen en el video (#python, #git,
     #apikeys…), después la etiqueta de apertura (#seguridad, #frontend…) y al final los de siempre
     (#programacion, #shorts, #reels, #tiktok…).
4. Te avisa: «Tu video "…" está listo: /home/rocko/Videos/….mp4, con su descripción y hashtags en ….txt».
   «Abre el video» abre el de `~/Videos`.

Lo mismo pasa con tus shorts hechos a mano: «renderiza el short 4» deja «No hardcodees tus API keys.mp4» y
su `.txt` en `~/Videos`.

**Para controlarlo desde el guion** (opcional, encima del título):

```
hashtags: #devtips #git          ← van los primeros
descripcion: Tu propio texto      ← sustituye a la descripción automática
fuente: Mi curso de Python        ← añade un crédito
# Título del video
```

---

## 4. Por qué los hashtags no salen de las palabras del título

En la primera versión salían cosas como #deshaz, #debes o #dominar, porque sacaba palabras sueltas de títulos
como «Deshaz tu último commit». Sin un modelo de lenguaje, ARIS no sabe qué palabra es el tema. Ahora:
- Usa una lista de términos técnicos que reconoce: commit, api keys, .env, debounce, React…
- Usa el título como tema solo cuando lo es («Los diccionarios en 30 segundos» → #diccionarios).

Así quedaron tus shorts:

| Video | Hashtags del tema |
|---|---|
| Deshaz tu último commit | #git #commit |
| No hardcodees tus API keys | #git #github #api #apikeys #variablesdeentorno #seguridad |
| 3 cosas que debes dominar | #javascript #html #css #react #nextjs #flexbox #promesas #funciones |
| Los diccionarios en 30 segundos | #python #diccionarios #listas |

---

## 5. Cosas que vi al revisar el video y arreglé

- **«Mira este ejemplo, sacado de tus libros»:** el generador de guiones ponía esa frase. En un video
  público, «tus libros» no tiene sentido para quien lo ve. Ahora pone «Fíjate en este ejemplo». El video de
  los diccionarios ya grabado **sigue diciendo la frase vieja**. Si quieres arreglarlo: «edita el guion»,
  cambia esa línea y «haz el video». Solo vuelve a grabar esa escena.
- **Dura 27 s**, menos de los 30–45 s que pides. ARIS ya lo avisa al terminar. Habría que alargar un poco
  el guion.

---

## 6. Lo que te toca decidir: la carpeta vieja del escritorio

`/home/rocko/Desktop/SHORTS` **sigue existiendo** (2,8 GB). Comprobé que todo su contenido está en el sitio
nuevo: las únicas diferencias son los archivos que el video nuevo actualizó y una caché de compilación.
Intenté borrarla, pero el sistema de permisos me lo impidió por ser un borrado grande que no me habías
pedido de forma explícita. Me parece razonable que lo decidas tú.

- ARIS **ya no la usa**: busca primero `A.R.I.S/SHORTS`.
- Borrarla libera 2,8 GB en `/home`, que está al 85 % (quedan 5,3 GB).
- Para borrarla: `rm -rf /home/rocko/Desktop/SHORTS`, o dime «bórrala» y lo hago yo.

---

## 7. Pruebas

- 98 de 98 pruebas automáticas pasan, 3 de ellas nuevas: descripción y hashtags, hashtags del guion y
  título que no es tema, copia a Videos con nombre limpio.
- Prueba real completa: guion → tu voz clonada → render → `~/Videos` con `.txt`. Revisé formato, audio
  (volumen medio −23 dB, sin silencios largos) y 4 fotogramas.

## 8. Archivos tocados

| Archivo | Cambio |
|---|---|
| `A.R.I.S/SHORTS/` | **Nuevo**: el contenido de SHORTS, con enlaces a sus programas |
| `~/.local/share/aris/shorts/` | **Nuevo**: `node_modules`, `venv-tools`, `voz-venv` |
| `core/aris/config.py` | `SHORTS` y `VIDEOS` (lee tu carpeta de Videos del sistema) |
| `core/aris/videos.py` | Busca SHORTS dentro de ARIS; `titulo_de`, `descripcion`, `hashtags`, `entregar`, créditos |
| `core/aris/habilidades/videos.py` | Entrega también los shorts hechos a mano; «abre el video» abre el de Videos; frase del guion |
| `core/tests/test_videos.py` | 3 pruebas nuevas |
| `SHORTS/README.md`, `PROYECTO.md` | Dónde vive cada cosa; nota de los enlaces simbólicos corregida |
