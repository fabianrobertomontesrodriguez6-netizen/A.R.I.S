export type ConsoleLine = {
  kind: 'log' | 'ok' | 'warn' | 'err' | 'cmd';
  text: string;
};

export type Scene =
  | {type: 'hook'; seconds: number; kicker: string; title: string; subtitle?: string}
  | {
      type: 'code';
      seconds: number;
      filename: string;
      code: string;
      /** Segundos que tarda en "escribirse" el código (por defecto 60% de la escena). */
      typingSeconds?: number;
      badge?: {text: string; tone: 'bad' | 'good'};
    }
  | {type: 'browser'; seconds: number; url: string; title: string; lines: ConsoleLine[]}
  | {type: 'cta'; seconds: number; title: string; subtitle: string};

export type Caption = {
  /** segundos desde el inicio del short */
  from: number;
  to: number;
  /** Envuelve palabras con *asteriscos* para resaltarlas con el color de acento. */
  text: string;
};

export type ShortConfig = {
  id: string;
  accent: string;
  accent2: string;
  /** Pista de fondo dentro de /public (p. ej. 'music/short3.mp3'). */
  musicFile: string;
  /** Voz en off dentro de /public; `endsAt` = segundo en que deja de hablar (la música sube). */
  voice?: {file: string; endsAt: number};
  scenes: Scene[];
  captions: Caption[];
};

/** Props que se pueden sobreescribir desde la CLI con --props='{"music":true}' */
export type ShortProps = {
  /** Reproduce la pista `musicFile` del short de fondo. */
  music: boolean;
  /** Volumen de la música (0-1). */
  musicVolume: number;
  /** Reproduce la voz en off del short (si tiene) y baja la música mientras habla. */
  voice: boolean;
  /** Muestra /public/screen.mp4 dentro del marco de navegador en vez del contenido simulado. */
  screenRecording: boolean;
};
