# Informe 07 — Documentarse en internet

**Fecha:** 2 de diciembre de 2026, 13:45
**Lo que pediste:** «que también acceda a internet para buscar información que no sepa y se documente; entrena con
esos datos después de responderme», y luego: «no solo en Wikipedia, también en páginas web y otros sitios; en el
caso de código, en la documentación oficial».
**Estado al terminar:** hecho y probado en la ARIS de verdad. Cambia una regla de antes («internet solo para lo
tuyo»): ahora también sale a internet cuando no sabe algo. Lo he anotado en `CLAUDE.md`.

---

## 1. Cómo funciona

1. Le preguntas algo («¿qué es…?», «¿quién fue…?», «¿cómo hago… en Python?»).
2. **Si lo sabe** (sus libros, su Wikipedia sin conexión, lo ya aprendido), responde sin internet.
3. **Si no lo sabe**, lo busca en internet, te responde con un resumen, el código si es de programación y **la
   fuente con su enlace**.
4. **Después de responderte**, en segundo plano, guarda lo encontrado en `Biblioteca/Internet/<fuente>/` y lo lee
   como un libro más (fragmentos, definiciones y vectores de sentido). **La próxima vez lo sabe sin internet.**
5. **Si no hay conexión**, te lo dice, lo apunta en sus tareas y cada 10 minutos mira si volvió. Cuando vuelve se
   documenta sola y te avisa: «Volvió internet y me documenté sobre…».

También se lo puedes pedir tú: «documéntate sobre…», «infórmate de…», «averigua quién fue…», «busca información
sobre…», «aprende sobre…», y «búscalo en internet» o «investígalo» justo después de algo que no supo.

## 2. Dónde busca

| Si la pregunta es de… | Busca primero en | Y además |
|---|---|---|
| **Python** | Documentación oficial de Python **en español** (por su índice: 20.625 entradas; prefiere el tutorial) | Stack Overflow en español |
| **JavaScript, HTML, CSS** | **MDN** (Mozilla), en español | Stack Overflow en español |
| **C#, .NET, PowerShell** | **Microsoft Learn**, en español | Stack Overflow en español |
| Otro código (git, SQL, errores…) | Stack Overflow en español (la respuesta **aceptada**) | Wikipedia |
| Todo lo demás | **Wikipedia** en español | Respuesta rápida de DuckDuckGo |

**Lo que no puede hacer, dicho claro:** buscar en «cualquier página web» como Google. Probé DuckDuckGo, Bing y
Mojeek: bloquean a los programas o devuelven páginas vacías, y los que funcionan bien (Google, Brave) piden una clave
de pago o con tarjeta. Por eso usa fuentes con una puerta oficial para programas. Si un día quieres búsqueda web
general, se puede añadir la de Brave con una clave tuya.

**Privacidad:** solo sale a internet lo que busca. Nada tuyo: el programa se presenta con un nombre genérico.

## 3. Cómo lo probé

**Con fuentes reales** (antes de enchufarlo a ARIS), 1–2 s por pregunta:
- «tuplas en python» → tutorial oficial «Tuplas y secuencias», con su ejemplo de código.
- «diccionarios en python» → tutorial «Diccionarios»; «bucle for» → «La sentencia for»; «leer un archivo» →
  «Reading and writing files»; «ordenar una lista» → `list.sort` (esa página aún no está traducida).
- «array map en javascript» → MDN `Array.prototype.map()`; «flexbox css» → MDN «Flexbox».
- «agujeros negros», «Nikola Tesla», «qué es docker» → Wikipedia.

**Hablándole a la ARIS abierta** (`conversacion-internet.txt`):

| Le dije | ARIS |
|---|---|
| «documéntate sobre los agujeros negros» | Wikipedia en 1,7 s; se lo aprendió (34 pasajes) |
| «quién fue Nikola Tesla» | Lo sabía (Wikipedia sin conexión): no salió a internet |
| «cómo ordeno una lista en python» | Lo sabía (sus libros): no salió a internet |
| «documéntate sobre map en javascript» | MDN («Map», con el código) y Stack Overflow; se aprendió los dos |
| «infórmate de la cocina vasca» | Wikipedia, «Gastronomía del País Vasco» |
| «qué quedó pendiente» | Nada: todo aprendido en segundo plano |

**Pruebas automáticas:** **189**, todas bien. Las 10 nuevas usan un internet falso. Comprueban: responder y después
aprender, saberlo luego sin conexión, buscar solo lo que no sabe, no tener internet → apuntarlo → aprenderlo al
volver, no decir cosas de otro tema, que el código no se lea en voz alta, que solo se mande el tema, y el lector de
páginas (sin menús ni pies, la sección justa, el código con sus saltos de línea).

**Comprensión:** examen fijo 96 % (86/90) y frases nuevas 88 % (44/50), dentro del margen que medí en el informe 05.

## 4. Errores míos (arreglados)

- El lector de páginas, al saltarse los «¶» de los títulos, se saltaba **todo lo que venía después**. Lo cazó
  la prueba con la documentación de Python.
- El primer orden de la documentación de Python elegía mal («leer un archivo» → una sección de asyncio). Lo
  arreglé contando cuántas de tus palabras cubre cada sección (en español o su nombre en inglés) y prefiriendo el
  tutorial.
- Microsoft Learn devolvió la portada de .NET y, después, una página que pide iniciar sesión. Ahora exige que
  hable de lo preguntado y descarta las dos cosas.
- Dos saltos de línea se colaron dentro de cadenas al editar; los cazaron las pruebas.

## 5. Lo que queda

- «map» sin más es ambiguo: buscó el objeto `Map` y no el método `array.map()`. Si dices «el método map de los
  arrays», acierta.
- Microsoft Learn es la fuente más floja: para «ordenar una lista en C#» acabó respondiendo Stack Overflow.
- Más documentación oficial cuando quieras: Godot (tus juegos), Git, PHP, C/C++…

## 6. Qué cambió de verdad

- ARIS ahora **usa internet por su cuenta** cuando no sabe algo (antes solo cuando tú lo pedías).
- En `Biblioteca/Internet/` hay 4 documentos de las pruebas: Agujero negro, Gastronomía del País Vasco, Map (MDN)
  y una respuesta de Stack Overflow.

## 7. Archivos tocados

`core/aris/internet.py` (nuevo: fuentes, lector de páginas, aprender, reintentar), `core/aris/habilidades/saber.py`
(«documentarse»; la Wikipedia sin conexión pasa a internet si no lo tiene), `core/aris/habilidades/libros.py` («qué
es» y preguntas a los libros pasan a internet si no está claro), `core/aris/nucleo.py`, `core/aris/servidor.py`
(reintento cada 10 min), `core/aris/intenciones.py`, `core/aris/cerebro.py`, `core/tests/test_internet.py` (nuevo).
