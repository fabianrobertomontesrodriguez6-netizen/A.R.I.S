import type {Caption, Scene, ShortConfig} from '../types';
import {FPS} from '../theme';

/** Lo que escribe `voz/generar_voz.py` en src/shorts/<short>.timings.json. */
export type Timings = {
  total: number;
  segments: {scene: string; from: number; to: number; captions: Caption[]}[];
};

type Distribute<T> = T extends unknown ? Omit<T, 'seconds'> : never;
/** Una escena sin duración: la pone la voz. */
export type Visual = Distribute<Scene>;

const snap = (s: number) => Math.round(s * FPS) / FPS;

/**
 * Escenas, subtítulos y voz de un short narrado: cada segmento del guion es una escena
 * que cambia a mitad de la pausa entre dos segmentos.
 */
export const fromTimings = (
  name: string,
  timings: Timings,
  visuals: Record<string, Visual>,
): Pick<ShortConfig, 'scenes' | 'captions' | 'voice'> => {
  const segs = timings.segments;
  const scenes = segs.map((seg, i): Scene => {
    const start = i === 0 ? 0 : snap((segs[i - 1].to + seg.from) / 2);
    const end = i === segs.length - 1 ? snap(timings.total) : snap((seg.to + segs[i + 1].from) / 2);
    const seconds = end - start;
    const v = visuals[seg.scene];
    if (!v) throw new Error(`${name}: escena desconocida "${seg.scene}"`);
    return v.type === 'code' ? {...v, seconds, typingSeconds: v.typingSeconds ?? seconds * 0.55} : {...v, seconds};
  });
  return {
    scenes,
    captions: segs.flatMap((s) => s.captions),
    voice: {file: `voz/${name}.wav`, endsAt: segs[segs.length - 1].to},
  };
};
