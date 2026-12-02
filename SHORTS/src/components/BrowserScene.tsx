import React from 'react';
import {AbsoluteFill, OffthreadVideo, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, fonts} from '../theme';
import type {ConsoleLine} from '../types';

const lineStyle: Record<ConsoleLine['kind'], {color: string; prefix: string; bg: string}> = {
  cmd: {color: colors.fn, prefix: '›', bg: 'transparent'},
  log: {color: colors.text, prefix: ' ', bg: 'transparent'},
  ok: {color: colors.good, prefix: '✓', bg: 'rgba(74,222,128,0.08)'},
  warn: {color: colors.warn, prefix: '!', bg: 'rgba(251,191,36,0.10)'},
  err: {color: colors.bad, prefix: '✕', bg: 'rgba(248,113,113,0.10)'},
};

/** Contenido simulado mientras no exista /public/screen.mp4 */
const FakePage: React.FC<{title: string; lines: ConsoleLine[]; accent: string}> = ({title, lines, accent}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const perLine = Math.round(fps * 0.7);

  return (
    <div style={{display: 'flex', flexDirection: 'column', height: '100%'}}>
      {/* "página" */}
      <div style={{padding: '40px 44px 30px', borderBottom: `2px solid ${colors.panelBorder}`}}>
        <div style={{fontFamily: fonts.sans, fontWeight: 800, fontSize: 52, color: colors.text}}>{title}</div>
        <div style={{display: 'flex', gap: 18, marginTop: 26}}>
          {[0.9, 0.6, 0.75].map((w, i) => (
            <div
              key={i}
              style={{
                height: 22,
                width: `${w * 30}%`,
                borderRadius: 11,
                background: i === 0 ? `${accent}88` : 'rgba(255,255,255,0.10)',
              }}
            />
          ))}
        </div>
      </div>
      {/* devtools */}
      <div style={{flex: 1, background: '#0a0c16', display: 'flex', flexDirection: 'column'}}>
        <div
          style={{
            display: 'flex',
            gap: 34,
            padding: '16px 30px',
            fontFamily: fonts.sans,
            fontSize: 28,
            color: colors.muted,
            borderBottom: `2px solid ${colors.panelBorder}`,
          }}
        >
          <span>Elements</span>
          <span style={{color: colors.text, borderBottom: `3px solid ${accent}`, paddingBottom: 6}}>Console</span>
          <span>Network</span>
        </div>
        <div style={{padding: '18px 0'}}>
          {lines.map((l, i) => {
            const appear = 12 + i * perLine;
            const p = spring({frame: frame - appear, fps, config: {damping: 18}});
            if (frame < appear) return null;
            const s = lineStyle[l.kind];
            return (
              <div
                key={i}
                style={{
                  display: 'flex',
                  gap: 18,
                  padding: '12px 30px',
                  fontFamily: fonts.mono,
                  fontSize: 32,
                  lineHeight: 1.4,
                  color: s.color,
                  background: s.bg,
                  borderBottom: '1px solid rgba(255,255,255,0.04)',
                  opacity: p,
                  transform: `translateX(${interpolate(p, [0, 1], [-40, 0])}px)`,
                  whiteSpace: 'pre-wrap',
                }}
              >
                <span style={{width: 24, flexShrink: 0}}>{s.prefix}</span>
                <span>{l.text}</span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

export const BrowserScene: React.FC<{
  url: string;
  title: string;
  lines: ConsoleLine[];
  accent: string;
  screenRecording: boolean;
}> = ({url, title, lines, accent, screenRecording}) => {
  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', paddingBottom: 420, paddingTop: 120}}>
      <div
        style={{
          width: 980,
          height: 1180,
          borderRadius: 32,
          overflow: 'hidden',
          background: colors.panel,
          border: `2px solid ${colors.panelBorder}`,
          boxShadow: `0 40px 120px rgba(0,0,0,0.6), 0 0 80px ${accent}22`,
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        {/* chrome del navegador falso */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 14,
            padding: '22px 26px',
            background: '#161a2b',
            borderBottom: `2px solid ${colors.panelBorder}`,
          }}
        >
          {['#ff5f57', '#febc2e', '#28c840'].map((c) => (
            <div key={c} style={{width: 22, height: 22, borderRadius: 11, background: c}} />
          ))}
          <div
            style={{
              marginLeft: 18,
              flex: 1,
              fontFamily: fonts.mono,
              fontSize: 28,
              color: colors.muted,
              background: 'rgba(255,255,255,0.06)',
              borderRadius: 999,
              padding: '10px 26px',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            <span style={{color: colors.good}}>https://</span>
            {url}
          </div>
        </div>
        <div style={{flex: 1, position: 'relative', overflow: 'hidden'}}>
          {screenRecording ? (
            <OffthreadVideo
              src={staticFile('screen.mp4')}
              muted
              style={{width: '100%', height: '100%', objectFit: 'cover'}}
            />
          ) : (
            <FakePage title={title} lines={lines} accent={accent} />
          )}
        </div>
      </div>
    </AbsoluteFill>
  );
};
