import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {colors, fonts} from '../theme';
import type {Scene, ShortConfig, ShortProps} from '../types';
import {Background} from './Background';
import {BrowserScene} from './BrowserScene';
import {Captions} from './Captions';
import {CodeScene} from './CodeScene';
import {CtaScene} from './CtaScene';
import {HookScene} from './HookScene';
import {SceneTransition} from './SceneTransition';

export const sceneFrames = (s: Scene, fps: number) => Math.round(s.seconds * fps);
export const totalFrames = (cfg: ShortConfig, fps: number) =>
  cfg.scenes.reduce((acc, s) => acc + sceneFrames(s, fps), 0);

const TopBar: React.FC<{label: string; accent: string; accent2: string}> = ({label, accent, accent2}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const progress = frame / (durationInFrames - 1);
  return (
    <>
      <div style={{position: 'absolute', top: 0, left: 0, right: 0, height: 10, background: 'rgba(255,255,255,0.08)'}}>
        <div
          style={{
            width: `${progress * 100}%`,
            height: '100%',
            background: `linear-gradient(90deg, ${accent}, ${accent2})`,
          }}
        />
      </div>
      <div
        style={{
          position: 'absolute',
          top: 70,
          left: 0,
          right: 0,
          textAlign: 'center',
          fontFamily: fonts.mono,
          fontSize: 32,
          color: colors.muted,
          letterSpacing: 4,
        }}
      >
        {label}
      </div>
    </>
  );
};

/** Factor de volumen de la música mientras suena la voz (ducking). */
const DUCK = 0.35;

const Music: React.FC<{file: string; volume: number; voiceEndsAt?: number}> = ({file, volume, voiceEndsAt}) => {
  const {durationInFrames, fps} = useVideoConfig();
  const duck = (f: number) =>
    voiceEndsAt === undefined
      ? 1
      : interpolate(f, [voiceEndsAt * fps, voiceEndsAt * fps + fps / 2], [DUCK, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        });
  return (
    <Audio
      src={staticFile(file)}
      loop
      volume={(f) =>
        duck(f) *
        interpolate(f, [0, fps, durationInFrames - fps, durationInFrames], [0, volume, volume, 0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      }
    />
  );
};

export const Short: React.FC<ShortProps & {config: ShortConfig}> = ({
  config,
  music,
  musicVolume,
  voice,
  screenRecording,
}) => {
  const {fps} = useVideoConfig();
  const {accent, accent2} = config;
  const voiced = voice && config.voice !== undefined;

  let from = 0;
  const sequences = config.scenes.map((scene, i) => {
    const duration = sceneFrames(scene, fps);
    const start = from;
    from += duration;
    let content: React.ReactNode = null;
    switch (scene.type) {
      case 'hook':
        content = <HookScene {...scene} accent={accent} accent2={accent2} />;
        break;
      case 'code':
        content = (
          <CodeScene
            filename={scene.filename}
            code={scene.code}
            badge={scene.badge}
            accent={accent}
            typingFrames={Math.round((scene.typingSeconds ?? scene.seconds * 0.6) * fps)}
          />
        );
        break;
      case 'browser':
        content = (
          <BrowserScene
            url={scene.url}
            title={scene.title}
            lines={scene.lines}
            accent={accent}
            screenRecording={screenRecording}
          />
        );
        break;
      case 'cta':
        content = <CtaScene title={scene.title} subtitle={scene.subtitle} accent={accent} accent2={accent2} />;
        break;
    }
    return (
      <Sequence key={i} from={start} durationInFrames={duration} name={`${i + 1}. ${scene.type}`}>
        <SceneTransition>{content}</SceneTransition>
      </Sequence>
    );
  });

  return (
    <AbsoluteFill style={{backgroundColor: colors.bg}}>
      <Background accent={accent} accent2={accent2} />
      {sequences}
      <TopBar label={config.id} accent={accent} accent2={accent2} />
      <Captions captions={config.captions} accent={accent} />
      {music ? (
        <Music file={config.musicFile} volume={musicVolume} voiceEndsAt={voiced ? config.voice?.endsAt : undefined} />
      ) : null}
      {voiced && config.voice ? <Audio src={staticFile(config.voice.file)} /> : null}
    </AbsoluteFill>
  );
};
