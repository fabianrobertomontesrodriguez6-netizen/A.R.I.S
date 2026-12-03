# Tareas diarias de ARIS

Una orden por línea, escrita como se la dirías a ARIS. Cada vez que ARIS se abre (y una vez al día si sigue abierta)
hace las que aún no ha hecho hoy y apunta detrás de « — » cómo fueron. Para añadir una tarea, añade una línea
«- [ ] orden». Para quitarla, borra la línea.

- [x] mídete — hecha 2026-12-03 08:22: Examen fijo: 85/90 (94.4 %). Frases nuevas: 47/50 (94.0 %). Aún no llego al 98 % en los dos. La vez anterior (2026-12-02 17:48): 98 % y 86 %.
- [x] Investiga que es logica de programacion, aprende que es para que funciona, aprende a usarla — hecha 2026-12-03 08:22: Busqué «logica de programacion, aprende que es para que funciona, aprende a usarla» en internet (documentación, Stack Overflow, Wikipedia) y no encontré nada que hable de eso.
- [x] Aprende a escribir codigo python — hecha 2026-12-03 08:22: ¿Qué es esto?

## Para Claude (lo que voy a hacerle a ARIS; ARIS NO ejecuta esta sección)

Lista numerada a propósito: ARIS solo hace las líneas «- [ ] orden». Cada punto se prueba hablándole a la ARIS
abierta y con sus archivos reales; si algo se rompe, se deshace el cambio. Pendiente de Fabián = no tocar sin su sí.

1. Informes del 2 dic que faltan: «refinar lo que recibe» y «base de hechos y redactor» (PDF en Informes ARIS/2026-12-02).
2. Medir con «mídete» tras los cambios del 2 dic (antes: 97,8 % fijo / 86 % nuevas) y anotarlo.
3. FALLO: preguntas que la red manda a otra orden: «explícame la diferencia entre una lista y una tupla», «qué es
   una tupla», «en qué se diferencia una tupla de una lista» → video_guion; «qué es la lógica de programación» →
   entrenarse_ia. Por eso el redactor no llega a responderlas. (Pedir a Fabián el sí: es la tarea 0 de plan.md.)
4. FALLO: tareas diarias marcadas [x] aunque ARIS no entendió («Aprende a escribir codigo python» → «¿Qué es esto?»).
5. Redactor: probar más temas hablándole (lista/diccionario, for/while, cadena/tupla). For/while no tiene hechos de
   «acción» suficientes: ver por qué y si el mapa v4 los saca de sus libros.
6. Pendiente de Fabián: «corrige tu respuesta» con Groq (punto 5 de la lista de mejoras).
7. Pendiente de Fabián: limpiar la basura vieja de Biblioteca/Internet (ahora solo se ignora al responder).
8. Pendiente de Fabián: tiempo con la ciudad dentro de la frase («mañana en Madrid»); charla y empatía; resumir un tema.
9. Preguntar a Fabián: core/aris/descartes.py (borrador sin terminar, fuera de git) y la carpeta ARIS-placeholder/.
10. Al empezar la sesión: volver a crear la ronda horaria (CronCreate, minuto 17), solo medir e informar.
11. Comprobar mañana lo que quedó a medias el 2 dic a las 18:20: (a) pasar `core/tests` (iba corriendo al cerrar; los
    nuevos test_redactar.py y test_refinar.py incluidos) y arreglar lo que falle; (b) volver a preguntarle «por qué el
    cielo es azul» y mirar en nucleo.log si Groq aprueba guardarlo ahora que repasa la frase que ARIS respondió.
