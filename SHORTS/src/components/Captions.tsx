import React from 'react';
import {interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, fonts} from '../theme';
import type {Caption} from '../types';

const renderHighlighted = (text: string, accent: string) =>
  text.split(/(\*[^*]+\*)/g).map((part, i) =>
    part.startsWith('*') && part.endsWith('*') ? (
      <span key={i} style={{color: accent}}>
        {part.slice(1, -1)}
      </span>
    ) : (
      <span key={i}>{part}</span>
    ),
  );

/** Subtítulos grandes centrados en el tercio inferior. */
export const Captions: React.FC<{captions: Caption[]; accent: string}> = ({captions, accent}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;

  const active = captions.find((c) => t >= c.from && t < c.to);
  if (!active) return null;

  const start = Math.round(active.from * fps);
  const end = Math.round(active.to * fps);
  const local = frame - start;

  const pop = spring({frame: local, fps, config: {damping: 14, stiffness: 180, mass: 0.6}});
  const scale = interpolate(pop, [0, 1], [0.85, 1]);
  const opacity = interpolate(frame, [start, start + 4, end - 4, end], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        position: 'absolute',
        left: 60,
        right: 60,
        top: 1440,
        height: 330,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <div
        style={{
          opacity,
          transform: `scale(${scale})`,
          fontFamily: fonts.sans,
          fontWeight: 900,
          fontSize: 66,
          lineHeight: 1.15,
          color: colors.text,
          textAlign: 'center',
          padding: '22px 36px',
          borderRadius: 28,
          background: 'rgba(5,6,12,0.72)',
          border: `2px solid ${colors.panelBorder}`,
          boxShadow: '0 20px 60px rgba(0,0,0,0.45)',
          textShadow: '0 4px 18px rgba(0,0,0,0.6)',
          letterSpacing: -0.5,
        }}
      >
        {renderHighlighted(active.text, accent)}
      </div>
    </div>
  );
};
