import type {ShortConfig} from '../types';
import timings from './short4.timings.json';
import {fromTimings, type Visual} from './voiced';

/**
 * "No hardcodees tus API keys", narrado con la voz clonada.
 * Las duraciones salen de short4.timings.json (`voz/generar_voz.py short4`, guion: voz/guiones/short4.json).
 */
const visuals: Record<string, Visual> = {
  hook: {type: 'hook', kicker: 'SEGURIDAD', title: 'No hardcodees tus API keys'},
  peligro: {
    type: 'code',
    filename: 'app.js',
    badge: {text: 'PELIGRO', tone: 'bad'},
    code: `const API_KEY = "sk_live_XXXXXXXX";

fetch(url, {
  headers: { key: API_KEY },
});`,
  },
  env: {
    type: 'code',
    filename: '.env  +  .gitignore',
    code: `# .env
API_KEY=tu_clave_aqui

# .gitignore
.env`,
  },
  seguro: {
    type: 'code',
    filename: 'app.js',
    badge: {text: 'SEGURO', tone: 'good'},
    code: `// node --env-file=.env app.js
const key = process.env.API_KEY;

if (!key) {
  throw new Error("Falta API_KEY");
}`,
  },
  check: {
    type: 'browser',
    url: 'localhost:3000',
    title: 'Mi App · dev',
    lines: [
      {kind: 'cmd', text: 'git status --ignored'},
      {kind: 'ok', text: '.env ignorado por git'},
      {kind: 'cmd', text: 'node --env-file=.env app.js'},
      {kind: 'ok', text: 'API_KEY cargada del entorno'},
      {kind: 'log', text: 'Servidor en localhost:3000'},
    ],
  },
  cta: {type: 'cta', title: 'Protege tus secretos', subtitle: 'Sígueme para más'},
};

export const short4: ShortConfig = {
  id: 'DEV TIPS · 04',
  accent: '#f43f5e',
  accent2: '#a855f7',
  musicFile: 'music/short4.mp3',
  ...fromTimings('short4', timings, visuals),
};
