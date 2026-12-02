import React from 'react';
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, fonts} from '../theme';

export const CtaScene: React.FC<{title: string; subtitle: string; accent: string; accent2: string}> = ({
  title,
  subtitle,
  accent,
  accent2,
}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const p = spring({frame, fps, config: {damping: 12}});
  const pulse = 1 + Math.sin(frame / 6) * 0.03;

  return (
    <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', padding: '0 80px', paddingBottom: 380}}>
      <div
        style={{
          fontFamily: fonts.sans,
          fontWeight: 900,
          fontSize: 104,
          lineHeight: 1.05,
          color: colors.text,
          textAlign: 'center',
          transform: `scale(${interpolate(p, [0, 1], [0.8, 1])})`,
          opacity: p,
          letterSpacing: -2,
        }}
      >
        {title}
      </div>
      <div
        style={{
          marginTop: 70,
          fontFamily: fonts.sans,
          fontWeight: 800,
          fontSize: 52,
          color: colors.bg,
          background: `linear-gradient(90deg, ${accent}, ${accent2})`,
          padding: '26px 60px',
          borderRadius: 999,
          transform: `scale(${pulse * Math.max(0, spring({frame: frame - 10, fps, config: {damping: 12}}))})`,
          boxShadow: `0 20px 60px ${accent}55`,
        }}
      >
        {subtitle}
      </div>
    </AbsoluteFill>
  );
};
