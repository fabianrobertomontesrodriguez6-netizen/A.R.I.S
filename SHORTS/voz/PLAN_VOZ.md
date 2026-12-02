# Plan: shorts con mi voz clonada + música original

Decidido el 2026-11-30.

## Decisiones
- **Voz**: clonar mi voz con **Chatterbox Multilingual** (Resemble AI, licencia MIT, se puede monetizar).
  Corre local en CPU (este PC no tiene GPU). Idioma: español (`language_id="es"`).
- **Música**: **opción B** = música 100 % generada por código (`musica/generar_musica.py`).
  Sin samples ni descargas → sin licencias ni reclamos de Content ID.

## Estado (hecho hoy)
- [x] Entorno Python 3.11 con Chatterbox en `voz/.venv` (CPU).
- [x] Herramientas (uv, numpy, scipy) en `.venv-tools`.
- [x] Música generada en `public/music/short1..5.mp3` (48 s, en loop):
  | Short | Estilo | BPM |
  |---|---|---|
  | short1 (app en 1 hora) | energético | 118 |
  | short2 (primer trabajo dev) | chill | 100 |
  | short3 (git reset) | lo-fi | 84 |
  | short4 (API keys) | oscuro | 96 |
  | short5 (debounce) | lo-fi | 88 |
  Regenerar/variar: cambiar `seed` en `PRESETS` y ejecutar
  `.venv-tools/bin/python musica/generar_musica.py [shortN]`.

## Lo que tengo que hacer yo (hoy)
Grabar **1–3 minutos** de mi voz y guardarla como `voz/muestra.wav` (vale .mp3/.m4a):
- Sitio silencioso, sin música ni eco, micro del móvil o auriculares a un palmo.
- Hablar en español, con el tono/energía que quiero en los shorts.
- Frases variadas (preguntas, exclamaciones, términos técnicos: "commit", "API key", "debounce").

## Pasos para mañana (Claude)
1. Limpiar la muestra con ffmpeg (mono, 24 kHz, recortar silencios, normalizar) → `voz/ref.wav`
   (Chatterbox usa ~10–20 s de referencia; elegir el mejor fragmento).
2. Escribir el **guion hablado** de cada short (más natural que los subtítulos) en `voz/guiones/shortN.txt`.
3. `voz/generar_voz.py`: genera `public/voz/shortN.wav` con mi voz por frase
   (parámetros a probar: `exaggeration` ~0.5–0.7, `cfg_weight` ~0.3–0.5).
4. Sincronizar: ajustar `seconds` de escenas y `from/to` de subtítulos (`src/shorts/data.ts`,
   `Short1.tsx`, `Short2.tsx`) a la duración real de cada frase. Mantener 30–45 s.
5. Remotion: nuevas props `voice: true` y música por short (`music/shortN.mp3` en vez de `music.mp3`),
   con *ducking* (bajar la música ~0.08 mientras hablo, ~0.25 sin voz).
6. Render: `npm run render:all` con `--props='{"music":true,"voice":true}'` y revisar.

