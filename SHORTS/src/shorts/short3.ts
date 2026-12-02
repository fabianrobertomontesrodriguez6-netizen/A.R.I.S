import type {ShortConfig} from '../types';
import timings from './short3.timings.json';
import {fromTimings, type Visual} from './voiced';

/**
 * "Git: deshacer el último commit", narrado con la voz clonada.
 * Las duraciones de escenas y subtítulos salen de short3.timings.json, que genera
 * `voz/generar_voz.py short3` (guion: voz/guiones/short3.json).
 */
const visuals: Record<string, Visual> = {
  hook: {type: 'hook', kicker: 'GIT', title: 'Deshaz tu último commit', subtitle: 'sin perder nada'},
  reset: {
    type: 'code',
    filename: 'terminal — bash',
    code: `# ¿commit demasiado pronto?
git reset --soft HEAD~1

# tus cambios siguen en stage
git status`,
  },
  revert: {
    type: 'code',
    filename: 'terminal — bash',
    badge: {text: 'YA HICE PUSH', tone: 'bad'},
    code: `# no reescribas la historia
git revert HEAD
git push`,
  },
  historial: {
    type: 'browser',
    url: 'github.com/tu-usuario/mi-repo/commits',
    title: 'Commits · main',
    lines: [
      {kind: 'ok', text: '9d04e11  Revert "WIP no mergear"'},
      {kind: 'warn', text: '3be71d0  WIP no mergear'},
      {kind: 'log', text: 'a1f9c2e  feat: login con OAuth'},
      {kind: 'log', text: '77c0b5a  chore: setup inicial'},
    ],
  },
  cta: {type: 'cta', title: 'Git sin miedo', subtitle: 'Sígueme para más'},
};

export const short3: ShortConfig = {
  id: 'DEV TIPS · 03',
  accent: '#f97316',
  accent2: '#f43f5e',
  musicFile: 'music/short3.mp3',
  ...fromTimings('short3', timings, visuals),
};
