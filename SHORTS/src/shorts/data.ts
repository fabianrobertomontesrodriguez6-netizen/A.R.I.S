import type {ShortConfig} from '../types';
import {short3} from './short3';
import {short4} from './short4';
import {short5} from './short5';
import {short6} from './short6';

/**
 * Contenido de los shorts. Cada escena dura `seconds`; la duración total del
 * video es la suma (todos entre 30 y 45 s). Los subtítulos usan segundos absolutos.
 */

/** Short de optional chaining: no está registrado (sin pista en public/music). */
export const short2: ShortConfig = {
  id: 'DEV TIPS · 02',
  accent: '#22d3ee',
  accent2: '#a3e635',
  musicFile: 'music/short2.mp3',
  scenes: [
    {type: 'hook', seconds: 3.5, kicker: 'JAVASCRIPT', title: '?. y ?? en 30 segundos'},
    {
      type: 'code',
      seconds: 8,
      filename: 'config.js',
      badge: {text: 'ANTES', tone: 'bad'},
      code: `const city =
  user && user.address &&
  user.address.city;

const port = config.port || 3000;
// si port es 0 -> 3000 (bug)`,
    },
    {
      type: 'code',
      seconds: 9,
      filename: 'config.js',
      badge: {text: 'AHORA', tone: 'good'},
      code: `const city = user?.address?.city;

const port = config.port ?? 3000;
// solo null/undefined -> 3000`,
    },
    {
      type: 'browser',
      seconds: 9,
      url: 'localhost:5173',
      title: 'Consola',
      lines: [
        {kind: 'cmd', text: 'user?.address?.city'},
        {kind: 'log', text: 'undefined   // sin TypeError'},
        {kind: 'cmd', text: '0 || 3000'},
        {kind: 'warn', text: '3000'},
        {kind: 'cmd', text: '0 ?? 3000'},
        {kind: 'ok', text: '0'},
      ],
    },
    {type: 'cta', seconds: 4, title: 'Código más limpio', subtitle: 'Sígueme para más'},
  ],
  captions: [
    {from: 0.3, to: 3.4, text: 'Dos operadores que *limpian* tu JS'},
    {from: 3.6, to: 7.5, text: 'Cadenas de *&&* para no romper nada...'},
    {from: 7.5, to: 11.4, text: 'y un *||* que convierte el 0 en bug'},
    {from: 11.6, to: 16, text: '*?.* se detiene si algo es null'},
    {from: 16, to: 20.4, text: '*??* solo actúa con null o undefined'},
    {from: 20.6, to: 25, text: 'Sin *TypeError* al acceder'},
    {from: 25, to: 29.4, text: 'Y el *0* se respeta'},
    {from: 29.6, to: 33.4, text: 'Sígueme para más *tips de JS*'},
  ],
};

export const templatedShorts = [
  {id: 'Short3', config: short3},
  {id: 'Short4', config: short4},
  {id: 'Short5', config: short5},
  {id: 'Short6', config: short6},
];
