import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, fonts} from '../theme';

export const HookScene: React.FC<{kicker: string; title: string; subtitle?: string; accent: string; accent2: string}> = ({
  kicker,
  title,
  subtitle,
  accent,
  accent2,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const words = title.split(' ');

  const kickerIn = spring({frame, fps, config: {damping: 15}});

  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', padding: '0 80px', paddingBottom: 380}}>
      <div
        style={{
          fontFamily: fonts.mono,
          fontSize: 38,
          fontWeight: 700,
          color: colors.bg,
          background: `linear-gradient(90deg, ${accent}, ${accent2})`,
          padding: '12px 28px',
          borderRadius: 999,
          marginBottom: 50,
          transform: `scale(${kickerIn})`,
          letterSpacing: 2,
        }}
      >
        {kicker}
      </div>
      <div style={{display: 'flex', flexWrap: 'wrap', justifyContent: 'center', gap: '0 28px'}}>
        {words.map((w, i) => {
          const p = spring({frame: frame - 6 - i * 4, fps, config: {damping: 16, stiffness: 140}});
          return (
            <span
              key={i}
              style={{
                fontFamily: fonts.sans,
                fontWeight: 900,
                fontSize: 118,
                lineHeight: 1.05,
                color: colors.text,
                opacity: p,
                transform: `translateY(${interpolate(p, [0, 1], [80, 0])}px)`,
                display: 'inline-block',
                letterSpacing: -2,
              }}
            >
              {w}
            </span>
          );
        })}
      </div>
      {subtitle ? (
        <div
          style={{
            marginTop: 50,
            fontFamily: fonts.mono,
            fontSize: 40,
            color: colors.muted,
            textAlign: 'center',
            opacity: interpolate(frame, [20, 35], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}),
          }}
        >
          {subtitle}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
