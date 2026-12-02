import type {Scene, ShortConfig} from '../types';
import {FPS} from '../theme';
import timings from './short6.timings.json';

/**
 * "3 cosas que deberías dominar antes de React/Next".
 * Las duraciones de escenas y subtítulos salen de short6.timings.json, que genera
 * `voz/generar_voz.py short6` a partir de la voz clonada (guion: voz/guiones/short6.json).
 */
type Visual =
  | {type: 'hook'; kicker: string; title: string; subtitle?: string}
  | {type: 'code'; filename: string; code: string; badge?: {text: string; tone: 'bad' | 'good'}}
  | {type: 'browser'; url: string; title: string; lines: Extract<Scene, {type: 'browser'}>['lines']}
  | {type: 'cta'; title: string; subtitle: string};

const visuals: Record<string, Visual> = {
  hook: {type: 'hook', kicker: 'ANTES DE REACT / NEXT', title: '3 cosas que debes dominar', subtitle: 'o vas a sufrir'},
  js: {
    type: 'code',
    filename: '1 · javascript.js',
    badge: {text: '1 / 3', tone: 'good'},
    code: `const activos = users
  .filter((u) => u.active)
  .map((u) => u.name);

const res = await fetch(url);
const data = await res.json();`,
  },
  htmlcss: {
    type: 'code',
    filename: '2 · index.html + styles.css',
    badge: {text: '2 / 3', tone: 'good'},
    code: `<main>
  <article class="card">
    <h2>Título</h2>
  </article>
</main>

.grid {
  display: grid;
  gap: 16px;
}`,
  },
  web: {
    type: 'browser',
    url: 'miapp.dev/api/users',
    title: '3 · Cliente ⇄ Servidor',
    lines: [
      {kind: 'cmd', text: 'GET /api/users'},
      {kind: 'ok', text: '200 OK · application/json'},
      {kind: 'cmd', text: 'POST /api/login'},
      {kind: 'err', text: '401 Unauthorized'},
      {kind: 'log', text: 'request → servidor → response'},
    ],
  },
  cta: {type: 'cta', title: '¿Cuál de las 3 te falta?', subtitle: 'Comenta y sígueme'},
};

const snap = (s: number) => Math.round(s * FPS) / FPS;
const segs = timings.segments;

const scenes: Scene[] = segs.map((seg, i) => {
  const start = i === 0 ? 0 : snap((segs[i - 1].to + seg.from) / 2);
  const end = i === segs.length - 1 ? snap(timings.total) : snap((seg.to + segs[i + 1].from) / 2);
  const seconds = end - start;
  const v = visuals[seg.scene];
  if (!v) throw new Error(`short6: escena desconocida "${seg.scene}"`);
  return v.type === 'code' ? {...v, seconds, typingSeconds: seconds * 0.55} : {...v, seconds};
});

export const short6: ShortConfig = {
  id: 'DEV TIPS · 06',
  accent: '#38bdf8',
  accent2: '#818cf8',
  musicFile: 'music/short6.mp3',
  voice: {file: 'voz/short6.wav', endsAt: segs[segs.length - 1].to},
  scenes,
  captions: segs.flatMap((s) => s.captions),
};
