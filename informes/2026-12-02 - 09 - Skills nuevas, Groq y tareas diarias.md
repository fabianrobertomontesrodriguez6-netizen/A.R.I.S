# Informe 09 — Skills nuevas, aprender con Groq y tareas diarias

**2 de diciembre de 2026, 16:55–17:25**

## Qué pidió Fabián

1. Más libros y que ARIS se documente en internet con su propio buscador (sin tocar su Firefox).
2. Skills útiles: programación, redactar y leer documentos .pdf y .docx, y conectar con IAs gratuitas para que entrene
   y se documente. Eligió **Groq** y que ARIS **entrene con sus respuestas** (cambia la decisión anterior de «sin LLM»).
3. Revisar por qué fallaban Groq e internet.
4. Un archivo `tareas-diarias.md` que ARIS lea y haga al abrirse, y un examen que tiene que aprobar con un 100 %, o al
   menos un 98 %. ARIS entrena con Groq; Claude solo comprueba sus avances.

## Qué hice (todo en la rama git `skills-nuevas`)

- **Redactar documentos** («hazme un documento sobre las tuplas»): Word (`python-docx`) y PDF (PyMuPDF) en
  `~/Documents/Documentos de ARIS/`, con secciones (qué es, para qué sirve, cómo se usa, ejemplo, fuentes) armadas con
  frases citadas de sus libros. Descarta las frases que remiten a nada («…por ejemplo:») o que están cortadas.
- **Resumir documentos** («resume el documento X»): PDF, Word, EPUB, TXT o HTML. Resumen por extractos (las frases
  más centrales) y apartados.
- **Revisar código:** a la revisión de Python le añadí `ruff` (fallos reales: valores por defecto mutables, `except:`
  sin tipo…), explicados en español y sin crear carpetas de caché en tus proyectos.
- **Libros libres** («busca un libro de python»): baja un libro entero de Wikilibros (CC BY-SA) y se lo aprende.
  Hoy se bajó **«Python»** (169 KB).
- **Groq, con su SDK oficial (`groq-python`):**
  - «aprende de la ia»: Groq escribe frases nuevas para cada orden. ARIS entrena una red candidata, se examina
    antes y después, y solo se queda con lo aprendido si no empeora. Se tiran las frases que coinciden con los exámenes.
  - «pregúntale a la ia…»: responde citando el modelo y lo guarda en su biblioteca.
  - Clave con `./aris-consola groq`, que ahora comprueba que lo pegado parece una clave.
- **Tareas diarias** (`tareas-diarias.md`, `diarias.py`): una orden por línea. Al abrirse (y cada 15 min si cambió el
  día) hace las que no hizo hoy y apunta el estado: `[x]` hecha, `[~]` espera aprobación, `[!]` no pudo.
- **«mídete»** (`progreso.py`): se hace los dos exámenes, da la nota, los fallos y la comparación con la vez
  anterior, y lo guarda en el historial. Objetivo: 98 % o más en los dos. Apuntado en `CLAUDE.md`, junto a mi nuevo
  papel (solo comprobar avances).
- Documentarse en 7 temas de Motorflash (Symfony, MySQL, Xdebug, ssh-agent, OpenVPN bien; «docker compose» y
  «composer de php» mal, apuntado como tarea 15). Ya se puede preguntar a la IA: «docker compose» sale bien.

## Por qué fallaban Groq e «internet» (lo que encontré)

- **Groq:** la clave era válida. El proyecto de Groq de Fabián **tiene bloqueado `openai/gpt-oss-120b`** (y gpt-oss-20b
  y allam) «a nivel de proyecto». Mi primer código juntaba los errores 401 y 403 en «la clave no es válida» y yo
  diagnostiqué mal que era la clave. **Error mío.** Con el SDK se ve el motivo real. Ahora ARIS prueba los modelos en
  orden y usa **`qwen/qwen3.8-27b`**, que está permitido. Si Fabián activa gpt-oss en console.groq.com/settings/project/limits,
  lo usará solo.
- **Límite gratuito:** Qwen da 1000 tokens de salida por minuto. La primera vez le pedí 1226 de golpe y falló.
  Ajustado a peticiones pequeñas, sin «razonamiento» y con 40 s entre ellas.
- **«No tengo internet» con internet:** ARIS llamaba «sin internet» a cualquier error de un servidor. Era Wikilibros
  frenándola (error 429) al bajar 60 capítulos seguidos. Ahora distingue «sin conexión» de «el servidor respondió N»,
  espera y reintenta cuando el servidor lo pide, y apunta la causa en el registro.

## Cómo lo medí

- Todo probado **hablándole a la ARIS abierta**, que se recargó en caliente con cada cambio (unas 12 veces) sin cerrar
  la ventana.
- Pruebas automáticas: la última pasada completa (17:05) salió **toda bien**, ya con las de documentos, resumen, IA
  simulada sin internet y filtro del examen. Las de tareas diarias y los últimos cambios de Groq pasan por separado. No
  repetí la pasada completa al final para no quitarle RAM a ARIS mientras entrena.
- Entrenamiento con Groq: **en marcha** a la hora de este informe (17:22, 9 peticiones respondidas bien; tarda unos
  15 min). El resultado (frases, examen antes y después, si se las quedó) queda en el registro (línea «aprender de la IA»)
  y como aviso en la ventana. «mídete» se hará solo desde `tareas-diarias.md` cuando termine.
- Última nota medida (antes de Groq): examen fijo **87/90 (97 %)**. El examen de frases nuevas estaba en ~88 %:
  **aún lejos del 98 %** que pide Fabián.

## Errores míos

- Diagnostiqué mal el fallo de Groq (dije que era la clave; era el modelo bloqueado).
- Lancé el entrenamiento sin respetar el límite gratuito por minuto.
- No marqué al principio las skills largas como tareas: ARIS se recargó en mitad de un intento.
- Mi batería de pruebas, lanzada a la vez que ARIS arrancaba, la frenó (casi 90 s en volver) y dejó la RAM libre en
  882 MB. Con Firefox abierto y sin swap, conviene no hacerlo.

## Qué queda

- Ver el resultado del primer «aprende de la ia» y la nota de «mídete».
- Llegar al 98 % en las frases nuevas: ARIS entrenando con Groq cada día.
- **La clave de Groq quedó escrita en el chat:** conviene borrarla en Groq, crear otra y guardarla con
  `./aris-consola groq`. Lo mismo con la contraseña del sistema y la passphrase SSH.
- Licencia de `qwen/qwen3.8-27b`: los Qwen3 son Apache 2.0, pero esta versión no está verificada.
- Swap o zram en el PC (necesita sudo). Tarea 15 del plan.
- Fusionar `skills-nuevas` en `main` (hecho al cerrar este informe).

## Archivos tocados

Nuevos: `core/aris/ia.py`, `core/aris/diarias.py`, `core/aris/habilidades/documentos.py`,
`core/aris/habilidades/ia_externa.py`, `core/aris/habilidades/progreso.py`, `core/tests/test_documentos_ia.py`,
`core/tests/test_diarias.py`, `tareas-diarias.md`. Cambiados: `internet.py`, `intenciones.py`, `nucleo.py`,
`servidor.py`, `recarga.py`, `__main__.py`, `habilidades/__init__.py`, `habilidades/codigo.py`, `habilidades/saber.py`,
`CLAUDE.md`, `.gitignore`. En su Python portátil: `python-docx`, `ruff`, `groq`. Clave: `datos/usuario/groq.json`.
