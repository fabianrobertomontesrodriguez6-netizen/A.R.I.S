# Informe 03 — Correo, calendario y avisos

**Fecha:** 2 de diciembre de 2026
**Lo que pediste:** que ARIS sustituya a la IA en la nube y lo haga ella sola: escribir código, hacer videos,
cambios en el escritorio, commits, abrir el navegador y buscar, recibir tus correos y lo de Google, y
avisarte. Tus decisiones: **sin LLM** (código con plantillas), **internet solo para lo tuyo** y empezar por
**correo y avisos**.
**Estado al terminar:** hecho y probado hablándole a ARIS con un buzón y un calendario de prueba. **Falta
conectar tu cuenta real** (lo haces tú, por la contraseña) y que yo lo pruebe hablándole a ARIS con tu correo
de verdad.

---

## 1. Lo que cambié en mi forma de trabajar

Me llamaste la atención con razón: en el informe 02 el video lo lancé yo, llamando al código de ARIS por
dentro. A partir de ahora **una función solo está terminada cuando ARIS la hace sola al pedírsela**. Todas las
pruebas de este informe son frases dichas a ARIS («¿tengo correos nuevos?», «léeme el 1»…), y ella decide
qué hacer, igual que cuando tú le hablas.

También te dije claro qué no se puede: **escribir código nuevo y conversar libremente al nivel de una IA en
la nube no es posible en este equipo sin un modelo de lenguaje**. Elegiste no usarlo, así que el código será
con plantillas fijas y correctas. Lo amplío más adelante.

---

## 2. Qué puede hacer ARIS ahora

| Le dices | ARIS hace |
|---|---|
| «¿Tengo correos nuevos?», «revisa mi correo» | Mira tu buzón y te lista los sin leer: quién, asunto y cuándo |
| «Léeme el 1», «léeme el último correo» | Te lo lee: en pantalla entero, en voz los primeros ~600 caracteres (los enlaces los dice como «un enlace») |
| «Busca correos del banco», «lee el correo de Juan» | Busca en todo tu buzón, no solo en lo reciente |
| «¿Qué tengo hoy?», «¿qué tengo mañana?», «mi agenda de esta semana» | Tus eventos de Google Calendar **y** tus recordatorios de ARIS |
| «¿Cuál es mi próxima reunión?» | El siguiente evento de los próximos 30 días |
| «Hola» | Además del saludo: «Tienes 3 correos sin leer y 2 eventos hoy» |
| «Configura mi correo» | Te explica cómo conectarlo (la contraseña no se dice en voz alta) |

**Y sin que se lo pidas:**
- **Cada 5 minutos** mira si hay correo nuevo y te avisa: «Correo nuevo de Ana: "¿Quedamos?"». Si son
  varios, los agrupa.
- **15 minutos antes de cada evento** del calendario: «En 15 minutos: "Reunión de equipo", en Aula 3».
- Los avisos salen como notificación del escritorio y en voz alta. **De 23:00 a 8:00 solo por escrito**, para
  que no te hable de madrugada.
- La primera vez no te avisa de todo el correo antiguo, solo de lo que llegue a partir de entonces.

---

## 3. Seguridad: lo que ARIS NO hace con tu correo

- **Solo lectura.** Abre el buzón en modo lectura (`readonly`) y lee los mensajes con `BODY.PEEK`, que no los
  marca como leídos. No borra, no mueve, no envía, no marca nada. Hay una prueba que lo comprueba: el buzón
  falso **falla** si ARIS intenta cualquier otra orden.
- **Tu contraseña no pasa por mí ni por ningún otro sitio.** La escribes tú en la consola, que no la muestra
  en pantalla, y se guarda solo en `~/.local/share/aris/correo.json` con permisos 600 (solo tu usuario puede
  leerla). Lo mismo con el calendario.
- **Internet solo para esto:** ARIS habla con tu servidor de correo y con Google Calendar. El resto sigue sin
  conexión. Actualicé `PROYECTO.md`, que decía «no depende de internet».

---

## 4. Cómo lo hice y por qué así

- **Correo por IMAP**, el sistema estándar. Funciona con Gmail, Outlook, Yahoo, Nauta y casi cualquier
  proveedor, y solo usa lo que trae Python. ARIS adivina el servidor por tu dirección. Gmail exige una
  **contraseña de aplicación** (16 letras que creas en tu cuenta de Google): tu contraseña normal no sirve,
  y es más seguro porque la puedes revocar cuando quieras.
- **Calendario por la «dirección secreta iCal»** de Google Calendar. La otra opción, la API de Google, exige
  crear un proyecto en Google Cloud con credenciales OAuth: mucho más lío para solo leer. La dirección iCal
  es privada (quien la tenga ve tu calendario), por eso se guarda igual que la contraseña.
- Instalé dos librerías estándar (`icalendar` y `recurring-ical-events`) para entender bien los eventos que
  se repiten y las zonas horarias. Están añadidas a `instalar.sh`.
- ARIS guarda una copia local de las cabeceras (quién, asunto, fecha) para responder rápido y para el saludo,
  que no se conecta a internet.

---

## 5. Pruebas

Todo probado **hablándole a ARIS**, con un servidor de correo falso que se comporta como uno de verdad y un
calendario falso con tres tipos de evento: con hora, de todo el día y repetido cada día.

- Correos sin leer, leer por número, leer el último, buscar y leer de alguien, correo en HTML (lo pasa a
  texto), quitar lo citado de correos anteriores, contraseña mala (te explica lo de la contraseña de
  aplicación), sin configurar (te dice cómo), permisos 600, solo lectura.
- Avisos: no avisa de lo antiguo, avisa de lo nuevo una sola vez, y **el servidor de ARIS lo hace solo**
  (notificación y voz).
- Calendario: hoy, mañana, evento repetido, todo el día, próxima reunión, aviso 15 minutos antes una sola
  vez, mezcla con tus recordatorios.
- **120 de 120 pruebas pasan**, 22 de ellas nuevas.

**Comprensión** (`./aris-consola medir`): 100 % en el examen fijo y **90 % en el de frases nuevas** (igual que
antes). Dos cosas cambiaron:
- «¿Qué tengo para hoy?» ahora va a la **agenda**, que muestra calendario y recordatorios, en vez de solo
  recordatorios. Es a propósito y cambié la etiqueta del examen.
- Al añadir las órdenes nuevas, «qué sueño tengo» empezó a entenderse como «qué videos tengo». Lo arreglé
  con seguros: correo, agenda y lista de videos exigen su palabra clave (correo, calendario, video…).

---

## 6. Errores míos durante el trabajo

- El patrón de «próxima reunión» solo aceptaba «próximo» (masculino). Lo cazó una prueba y lo corregí.
- Una prueba simulaba la hora de forma que rompía también las fechas de los correos. Separé la comprobación
  «¿es de día?» en su propia función para probarla bien.

---

## 7. Lo que tienes que hacer tú (5 minutos)

En una terminal:

```
cd /media/rocko/NAILY/A.R.I.S
./aris-consola correo
./aris-consola calendario
```

- **Correo:** te pide tu dirección y la contraseña de aplicación. Si es Gmail, te explica dónde crearla
  (https://myaccount.google.com/apppasswords; hace falta tener activada la verificación en dos pasos). Al
  terminar, comprueba la conexión y te dice cuántos correos sin leer tienes.
- **Calendario:** pegas la «Dirección secreta en formato iCal» (Google Calendar → Configuración → tu
  calendario → Integrar el calendario). Puedes pegar varias, por ejemplo personal y trabajo.

Después de eso, dímelo y **lo pruebo con tu correo de verdad hablándole a ARIS**. Para no meter tu correo en
esta conversación, solo miraré los recuentos y los asuntos.

---

## 8. Lo siguiente (por el orden que elegiste)

1. Probar el correo con tu cuenta real.
2. Videos de punta a punta pidiéndoselos a ARIS («haz un video sobre…»).
3. Commits: «haz commit» → mira los cambios, propone el mensaje y pide aprobación.
4. Navegador: «busca X en internet».
5. Más plantillas de código y cambios en el escritorio.

## 9. Archivos tocados

| Archivo | Cambio |
|---|---|
| `core/aris/correo.py` | **Nuevo**: buzón IMAP en solo lectura, calendario iCal, secretos con permisos 600 |
| `core/aris/habilidades/correo.py` | **Nuevo**: las órdenes de correo y agenda, resumen para el saludo, textos de los avisos |
| `core/aris/servidor.py` | Revisa el correo cada 5 min y el calendario cada minuto; avisos en voz solo de día |
| `core/aris/nucleo.py` | ARIS tiene correo y calendario (solo la de verdad, no las de prueba) |
| `core/aris/intenciones.py` | Patrones y ejemplos de correo y agenda |
| `core/aris/cerebro.py` | Seguros para correo, agenda y lista de videos |
| `core/aris/habilidades/basicas.py` | El saludo cuenta correos sin leer y eventos de hoy |
| `core/aris/__main__.py` | `./aris-consola correo` y `./aris-consola calendario` |
| `core/tests/test_correo.py` | **Nuevo**: 22 pruebas |
| `core/tests/frases_reales.txt` | «Qué tengo para hoy» → agenda |
| `instalar.sh`, `PROYECTO.md` | Librerías nuevas; internet solo para lo tuyo; órdenes nuevas |
