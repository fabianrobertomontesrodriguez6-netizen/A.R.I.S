# Shorts con Remotion + TypeScript

Videos verticales **1080x1920 @ 30 fps** (Reels / Shorts / TikTok), 30–45 s cada uno:

| Composición | Tema | Duración | Música |
|---|---|---|---|
| `Short3` | Git: deshacer el último commit (con voz clonada) | según la voz | `public/music/short3.mp3` |
| `Short4` | No hardcodees API keys (.env) | 40.5 s | `public/music/short4.mp3` |
| `Short5` | Debounce en 7 líneas | 39.5 s | `public/music/short5.mp3` |

## Requisitos

- Node.js 18+ (probado con Node 22)
- No se necesitan API keys ni variables de entorno.

## Instalación

```bash
npm install
```

## Preview (Remotion Studio)

```bash
npm run dev
```

Abre la URL que muestra la terminal (por defecto http://localhost:3000) y elige `Short3`…`Short5`.

## Render a MP4

```bash
npm run render:short3   # -> out/short3.mp4
npm run render:short4   # -> out/short4.mp4
npm run render:short5   # -> out/short5.mp4
npm run render:all      # los 3 seguidos
```

Equivalente sin npm scripts:

```bash
npx remotion render src/index.ts Short3 out/short3.mp4
```

Códec H.264, `yuv420p` (configurado en `remotion.config.ts`), compatible con Instagram, YouTube y TikTok.

## Música y grabación de pantalla (opcionales)

Ver `public/LEEME.txt`.

- **Música**: cada short tiene su pista en `public/music/shortN.mp3` (campo `musicFile` en `src/shorts/data.ts`),
  activada por defecto. Son recortes de 46 s de [btahir/open-lofi](https://github.com/btahir/open-lofi)
  (CC0, dominio público, sin atribución). Para ajustar volumen o quitarla:
  ```bash
  npx remotion render src/index.ts Short3 out/short3.mp4 --props='{"musicVolume":0.15}'
  npx remotion render src/index.ts Short3 out/short3.mp4 --props='{"music":false}'
  ```
- **Grabación de pantalla**: coloca `public/screen.mp4`. Mientras no exista se muestra un marco de navegador falso con una consola simulada. Para usar el video:
  ```bash
  npx remotion render src/index.ts Short3 out/short3.mp4 --props='{"screenRecording":true}'
  ```
  ⚠️ Si activas `screenRecording` sin que exista `public/screen.mp4`, el render fallará.

## Voz clonada

Los shorts narrados (por ahora `Short3`) usan la voz clonada con Chatterbox a partir de `voz/ref.wav`:

```bash
npm run voz -- short3            # genera public/voz/short3.wav + src/shorts/short3.timings.json
npm run voz -- short3 --solo 1   # repite solo el segmento 1 (otra toma: añade --seed 12)
npm run render:short3
```

El guion está en `voz/guiones/short3.json` (`tts` = lo que se pronuncia, `caption` = el subtítulo) y los
visuales en `src/shorts/short3.ts`. Las escenas y subtítulos se sincronizan solos con la voz. La música baja
mientras habla; para renderizar sin voz: `--props='{"voice":false}'`.

## Estructura

```
src/
  index.ts              registerRoot
  Root.tsx              registra Short3..Short5 (duración calculada desde las escenas)
  types.ts              tipos de escenas, subtítulos y props
  theme.ts              colores, fuentes, tamaño y fps
  shorts/data.ts        ← CONTENIDO: escenas y subtítulos de cada short
  components/
    Short.tsx           plantilla: fondo, escenas en secuencia, barra de progreso, subtítulos, música
    Background.tsx      fondo oscuro con gradientes animados
    HookScene.tsx       título de apertura (slide por palabra)
    CodeScene.tsx       editor con efecto "typing" y resaltado de sintaxis propio
    BrowserScene.tsx    marco de navegador falso / screen.mp4
    CtaScene.tsx        llamada a la acción final
    Captions.tsx        subtítulos grandes centrados (*palabra* = resaltada)
    SceneTransition.tsx fade + slide entre escenas
```

## Editar contenido

Todo el texto está en `src/shorts/data.ts`. Cada escena tiene `seconds`; la duración del video es la suma
(Root.tsx lanza un error si un short queda fuera de 30–45 s). Los subtítulos usan segundos absolutos
(`from`/`to`) y puedes resaltar palabras con `*asteriscos*`.

Tipos de escena: `hook`, `code`, `browser`, `cta`.

## Fuentes

No se descargan fuentes: se usan las del sistema (`JetBrains Mono`/`Fira Code`/`DejaVu Sans Mono`… para código,
`Inter`/`Roboto`/`DejaVu Sans`… para texto). Si instalas JetBrains Mono o Inter localmente se usarán automáticamente.

## Dónde vive (desde el 2 dic 2026)

SHORTS está dentro de ARIS: `A.R.I.S/SHORTS`. Los programas pesados no caben bien en el disco NTFS (miles de
archivos pequeños, entornos de Python), así que viven en `~/.local/share/aris/shorts` y se enlazan:

| Aquí | Enlace a |
|---|---|
| `node_modules` | `~/.local/share/aris/shorts/node_modules` |
| `.venv-tools` | `~/.local/share/aris/shorts/venv-tools` |
| `voz/.venv` | `~/.local/share/aris/shorts/voz-venv` (Chatterbox, voz clonada) |

Los videos que hace ARIS se copian a `~/Videos` con el nombre del video y un `.txt` con la descripción y
los hashtags, listos para publicar.

## Shorts hechos por ARIS

ARIS (el asistente) hace videos con este programa sin internet. Escribe o lee guiones en texto en
`guiones-aris/<nombre>.md`, graba la voz con `voz/generar_voz.py` (tu voz clonada) o con Piper (la suya),
y renderiza la composición `ShortAris`, que recibe todo el contenido por un JSON:

```bash
npx remotion render src/index.ts ShortAris out/<nombre>.mp4 --props=voz/guiones/<nombre>.props.json
```

Formato del guion: ver la cabecera de `core/aris/videos.py` en ARIS, o di «nuevo guion» y te abre una plantilla.
