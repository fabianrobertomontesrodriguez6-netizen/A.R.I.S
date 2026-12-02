import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors} from '../theme';

export const Background: React.FC<{accent: string; accent2: string}> = ({accent, accent2}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const t = frame / durationInFrames;

  const x1 = interpolate(t, [0, 1], [20, 70]);
  const y1 = interpolate(t, [0, 1], [15, 35]);
  const x2 = interpolate(t, [0, 1], [85, 30]);
  const y2 = interpolate(t, [0, 1], [85, 65]);

  return (
    <AbsoluteFill style={{backgroundColor: colors.bg}}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${x1}% ${y1}%, ${accent}55 0%, transparent 45%),
                       radial-gradient(circle at ${x2}% ${y2}%, ${accent2}44 0%, transparent 50%),
                       linear-gradient(180deg, #0b0d18 0%, ${colors.bg} 60%, #05060a 100%)`,
        }}
      />
      {/* rejilla sutil */}
      <AbsoluteFill
        style={{
          opacity: 0.07,
          backgroundImage:
            'linear-gradient(rgba(255,255,255,0.6) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.6) 1px, transparent 1px)',
          backgroundSize: '60px 60px',
          backgroundPosition: `0px ${-frame * 0.5}px`,
          maskImage: 'radial-gradient(ellipse at center, black 30%, transparent 75%)',
          WebkitMaskImage: 'radial-gradient(ellipse at center, black 30%, transparent 75%)',
        }}
      />
    </AbsoluteFill>
  );
};
