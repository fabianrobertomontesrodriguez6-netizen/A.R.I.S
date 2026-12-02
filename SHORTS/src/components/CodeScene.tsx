import React, {useMemo} from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, fonts} from '../theme';

type Token = {text: string; color: string};

const KEYWORDS = new Set([
  'const', 'let', 'var', 'function', 'return', 'if', 'else', 'for', 'of', 'in', 'await', 'async',
  'new', 'try', 'catch', 'throw', 'import', 'from', 'export', 'default', 'true', 'false', 'null',
  'undefined', 'class', 'this', 'typeof', 'while',
]);

const TOKEN_RE =
  /(\/\/[^\n]*|#[^\n]*)|("(?:[^"\\]|\\.)*"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_$][\w$]*)|(\s+)|([^\sA-Za-z_$\d])/g;

/** Resaltado de sintaxis mínimo (JS/TS/shell) sin dependencias externas. */
export const tokenize = (code: string): Token[] => {
  const tokens: Token[] = [];
  let m: RegExpExecArray | null;
  TOKEN_RE.lastIndex = 0;
  while ((m = TOKEN_RE.exec(code))) {
    const [all, comment, str, num, ident, ws, punct] = m;
    if (comment) tokens.push({text: all, color: colors.comment});
    else if (str) tokens.push({text: all, color: colors.string});
    else if (num) tokens.push({text: all, color: colors.number});
    else if (ident) {
      const next = code[TOKEN_RE.lastIndex];
      const color = KEYWORDS.has(ident) ? colors.keyword : next === '(' ? colors.fn : colors.text;
      tokens.push({text: all, color});
    } else if (ws) tokens.push({text: all, color: colors.text});
    else if (punct) tokens.push({text: all, color: colors.punct});
  }
  return tokens;
};

export const CodeScene: React.FC<{
  filename: string;
  code: string;
  typingFrames: number;
  accent: string;
  badge?: {text: string; tone: 'bad' | 'good'};
}> = ({filename, code, typingFrames, accent, badge}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const tokens = useMemo(() => tokenize(code), [code]);

  const startDelay = 8;
  const visibleChars = Math.floor(
    interpolate(frame, [startDelay, startDelay + typingFrames], [0, code.length], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
    }),
  );
  const doneTyping = visibleChars >= code.length;
  const cursorOn = !doneTyping || Math.floor(frame / 15) % 2 === 0;

  let remaining = visibleChars;
  const rendered: React.ReactNode[] = [];
  for (let i = 0; i < tokens.length && remaining > 0; i++) {
    const t = tokens[i];
    const slice = t.text.slice(0, remaining);
    remaining -= slice.length;
    rendered.push(
      <span key={i} style={{color: t.color}}>
        {slice}
      </span>,
    );
  }

  const lineCount = code.split('\n').length;
  const badgeIn = spring({frame: frame - (startDelay + typingFrames + 4), fps, config: {damping: 12}});

  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', paddingBottom: 420, paddingTop: 120}}>
      <div
        style={{
          width: 980,
          borderRadius: 32,
          background: colors.panel,
          border: `2px solid ${colors.panelBorder}`,
          boxShadow: `0 40px 120px rgba(0,0,0,0.6), 0 0 0 1px ${accent}22, 0 0 80px ${accent}22`,
          overflow: 'hidden',
          position: 'relative',
        }}
      >
        {/* barra de título */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            padding: '24px 30px',
            background: 'rgba(255,255,255,0.03)',
            borderBottom: `2px solid ${colors.panelBorder}`,
          }}
        >
          {['#ff5f57', '#febc2e', '#28c840'].map((c) => (
            <div key={c} style={{width: 22, height: 22, borderRadius: 11, background: c}} />
          ))}
          <div
            style={{
              marginLeft: 20,
              fontFamily: fonts.mono,
              fontSize: 30,
              color: colors.muted,
              padding: '6px 18px',
              borderRadius: 10,
              background: 'rgba(255,255,255,0.05)',
              borderBottom: `3px solid ${accent}`,
            }}
          >
            {filename}
          </div>
        </div>
        {/* código */}
        <div style={{display: 'flex', padding: '34px 30px 40px 20px'}}>
          <div
            style={{
              fontFamily: fonts.mono,
              fontSize: 36,
              lineHeight: 1.55,
              color: colors.comment,
              textAlign: 'right',
              paddingRight: 26,
              userSelect: 'none',
              minWidth: 50,
            }}
          >
            {Array.from({length: lineCount}, (_, i) => (
              <div key={i}>{i + 1}</div>
            ))}
          </div>
          <pre
            style={{
              margin: 0,
              fontFamily: fonts.mono,
              fontSize: 36,
              lineHeight: 1.55,
              color: colors.text,
              whiteSpace: 'pre',
              flex: 1,
              position: 'relative',
            }}
          >
            {/* texto invisible completo para reservar el alto del bloque */}
            <span style={{visibility: 'hidden'}}>{code}</span>
            <span style={{position: 'absolute', inset: 0}}>
              {rendered}
              <span
                style={{
                  display: 'inline-block',
                  width: 20,
                  height: 44,
                  marginBottom: -8,
                  background: accent,
                  opacity: cursorOn ? 0.9 : 0,
                }}
              />
            </span>
          </pre>
        </div>
        {badge ? (
          <div
            style={{
              position: 'absolute',
              top: 18,
              right: 24,
              fontFamily: fonts.sans,
              fontWeight: 900,
              fontSize: 34,
              color: colors.bg,
              background: badge.tone === 'good' ? colors.good : colors.bad,
              padding: '8px 22px',
              borderRadius: 999,
              transform: `scale(${Math.max(0, badgeIn)}) rotate(${interpolate(badgeIn, [0, 1], [-12, 0])}deg)`,
            }}
          >
            {badge.text}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
