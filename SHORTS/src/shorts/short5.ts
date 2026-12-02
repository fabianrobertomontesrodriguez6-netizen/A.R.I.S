import type {ShortConfig} from '../types';
import timings from './short5.timings.json';
import {fromTimings, type Visual} from './voiced';

/**
 * "Debounce en 7 líneas", narrado con la voz clonada.
 * Las duraciones salen de short5.timings.json (`voz/generar_voz.py short5`, guion: voz/guiones/short5.json).
 */
const visuals: Record<string, Visual> = {
  hook: {type: 'hook', kicker: 'FRONTEND', title: 'Debounce en 7 líneas'},
  lento: {
    type: 'code',
    filename: 'search.js',
    badge: {text: 'LENTO', tone: 'bad'},
    code: `input.oninput = (e) => {
  // 1 petición por tecla
  fetch("/api?q=" + e.target.value);
};`,
  },
  debounce: {
    type: 'code',
    filename: 'search.js',
    badge: {text: 'RÁPIDO', tone: 'good'},
    code: `const debounce = (fn, ms) => {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(
      () => fn(...args), ms);
  };
};

input.oninput = debounce((e) => {
  fetch("/api?q=" + e.target.value);
}, 300);`,
  },
  resultado: {
    type: 'browser',
    url: 'localhost:5173/buscar',
    title: 'Buscador',
    lines: [
      {kind: 'cmd', text: 'Escribiendo "remotion"...'},
      {kind: 'err', text: 'Sin debounce: 8 peticiones'},
      {kind: 'ok', text: 'Con debounce: 1 petición'},
      {kind: 'log', text: 'GET /api?q=remotion  200  38ms'},
    ],
  },
  cta: {type: 'cta', title: 'Menos requests, más velocidad', subtitle: 'Sígueme para más'},
};

export const short5: ShortConfig = {
  id: 'DEV TIPS · 05',
  accent: '#a3e635',
  accent2: '#22d3ee',
  musicFile: 'music/short5.mp3',
  ...fromTimings('short5', timings, visuals),
};
