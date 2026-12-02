# Informe 04 — Prueba del correo y el calendario reales

**Fecha:** 2 de diciembre de 2026, 11:05
**Lo que pediste:** «ya configuré el correo y el calendario, pruébalo».
**Estado al terminar:** el correo funciona con tu Gmail, hablándole a la ARIS abierta. El calendario funciona,
pero tu Google Calendar no tiene eventos próximos. Arreglé un fallo en el recuento de correos.

---

## 1. Cómo lo probé

- Comprobé que los dos archivos existen y tienen permisos 600 (solo tu usuario puede leerlos), **sin leer la
  contraseña ni la dirección del calendario**. Gmail con `imap.gmail.com` y un calendario de Google.
- Le hablé a la **ARIS abierta** con frases tuyas. Para no meter tu correo en mi conversación, añadí un
  **modo privado** a mi herramienta: veo remitentes y asuntos, y el texto de cada correo lo sustituyo por su
  longitud. **No he leído el contenido de ningún correo.**

## 2. Resultado

| Le dije | ARIS respondió | |
|---|---|---|
| (nada: lo hizo sola) | Ya había revisado tu buzón por su cuenta y guardado los 50 más recientes, sin avisarte de lo antiguo | Bien |
| «hola» | «Buenos días, Señor. Tienes 50 correos sin leer.» | **Mal**, ver abajo |
| «¿tengo correos nuevos?» (3,5 s) | Lista de los 8 más recientes: remitente, asunto, hace cuánto | Bien, pero decía «8 sin leer» |
| «léeme el 1» (2,8 s) | El correo de Google «Security alert» de las 10:51, entero | Bien |
| «léeme el último correo» | El mismo, al instante (ya lo tenía) | Bien |
| «qué tengo hoy / mañana / esta semana», «mi próxima reunión» | «No tienes nada en el calendario» | Correcto, ver abajo |

**Los «Security alert» de Google** de las 10:36 y 10:51 son normales: Google te avisa de que creaste una
contraseña de aplicación y de que una aplicación nueva (ARIS) entró en tu correo por IMAP.

**El calendario:** comprobé que ARIS lo descarga y lo lee bien (solo conté eventos, sin mirar títulos). Tu Google
Calendar tiene **un solo evento, del 1 de julio de 2025**. Por eso no hay nada próximo.

## 3. El fallo que arreglé

ARIS decía «Tienes **8** correos sin leer» porque contaba solo los que te enseñaba, y el saludo decía «**50**»
porque solo guarda en su copia las cabeceras de los 50 más recientes. Ahora usa el número que da Gmail:
**«Tienes 51 correos sin leer (te enseño los 8 más recientes)»**. Añadí una prueba para que no vuelva a pasar.
Pasan las 122 pruebas. Reinicié ARIS (cerré y abrí la ventana) para que use el arreglo, y lo comprobé hablándole.

## 4. Lo que falta probar (necesita tu ayuda)

Los **avisos automáticos** solo se pueden ver cuando pasa algo nuevo:
1. **Correo:** mándate un correo de prueba, o espera al siguiente. En menos de 5 minutos ARIS debería avisarte con
   una notificación y en voz alta: «Correo nuevo de …».
2. **Calendario:** crea en Google Calendar un evento de prueba para dentro de 20–30 minutos. 15 minutos antes,
   ARIS te avisará. Google tarda un rato en actualizar la dirección iCal, y ARIS descarga el calendario cada 15
   minutos, así que dale margen.

Si alguno no llega, dímelo y lo miro en el registro de ARIS.

## 5. Archivos tocados

| Archivo | Cambio |
|---|---|
| `core/aris/correo.py` | Guarda el número real de correos sin leer que da el servidor |
| `core/aris/habilidades/correo.py` | La lista y el saludo usan ese número |
| `core/tests/test_correo.py` | Prueba nueva: 13 sin leer → «13 (te enseño los 8 más recientes)» |
| `informes/conversar.py` | Modo privado (`PRIVADO=1`): no muestra el texto de los correos |
