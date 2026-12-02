import React from 'react';
import {Composition} from 'remotion';
import {Short, totalFrames} from './components/Short';
import {templatedShorts} from './shorts/data';
import {FPS, HEIGHT, WIDTH} from './theme';
import type {ShortConfig, ShortProps} from './types';

const defaultProps: ShortProps = {
  music: true,
  musicVolume: 0.25,
  voice: true,
  screenRecording: false,
};

const makeComponent = (config: ShortConfig) => {
  const C: React.FC<ShortProps> = (props) => <Short {...props} config={config} />;
  return C;
};

const templated = templatedShorts.map(({id, config}) => ({id, config, component: makeComponent(config)}));

/** Short hecho por ARIS: todo el contenido (escenas, subtítulos, voz) llega en --props=<archivo.json>. */
type ArisProps = ShortProps & {config: ShortConfig};
const ShortAris: React.FC<ArisProps> = ({config, ...props}) => <Short {...props} config={config} />;
const ejemploAris: ShortConfig = {
  id: 'ARIS',
  accent: '#38bdf8',
  accent2: '#818cf8',
  musicFile: 'music/short3.mp3',
  scenes: [
    {type: 'hook', seconds: 15, kicker: 'ARIS', title: 'Short hecho por ARIS'},
    {type: 'cta', seconds: 15, title: 'Pásale un guion', subtitle: '--props=archivo.json'},
  ],
  captions: [],
};

export const RemotionRoot: React.FC = () => (
  <>
    {templated.map(({id, config, component}) => {
      const frames = totalFrames(config, FPS);
      if (frames < 30 * FPS || frames > 45 * FPS) {
        throw new Error(`${id} dura ${frames / FPS}s; debe estar entre 30 y 45 s`);
      }
      return (
        <Composition
          key={id}
          id={id}
          component={component}
          durationInFrames={frames}
          fps={FPS}
          width={WIDTH}
          height={HEIGHT}
          defaultProps={defaultProps}
        />
      );
    })}
    <Composition
      id="ShortAris"
      component={ShortAris}
      durationInFrames={30 * FPS}
      fps={FPS}
      width={WIDTH}
      height={HEIGHT}
      defaultProps={{...defaultProps, config: ejemploAris}}
      calculateMetadata={({props}) => ({durationInFrames: totalFrames(props.config, FPS)})}
    />
  </>
);
