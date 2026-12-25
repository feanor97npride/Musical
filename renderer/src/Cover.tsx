// Capa para postar: fundo no momento do refrão e o título, sem legenda. Renderizada pela composição Capa (npm run still).
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { Background } from "./backgrounds/Background";
import { Scrim } from "./backgrounds/Scrim";
import { DEFAULT_PALETTE } from "./LyricVideo";
import { fontFor } from "./fonts";
import { TitleCard } from "./TitleCard";
import { beatPulse, chorusWeight } from "./timing";
import type { LyricProps } from "./types";

export const Cover: React.FC<LyricProps> = ({
  song,
  style,
  backgroundFile,
  clip,
  title,
}) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = (clip ? clip.start : 0) + frame / fps; // tempo da música, igual ao LyricVideo
  return (
    <AbsoluteFill>
      <Background
        kind={style.background}
        palette={song.theme?.palette ?? DEFAULT_PALETTE}
        intensity={chorusWeight(song.lines, t)}
        pulse={beatPulse(t, song.audio.bpm, song.audio.beats)}
        progress={frame / durationInFrames}
        file={backgroundFile}
        start={clip?.start}
      />
      <Scrim kind={style.background} palette={song.theme?.palette ?? DEFAULT_PALETTE} />
      {title && (
        <TitleCard title={title} font={fontFor(song.theme?.font)} alpha={1} />
      )}
    </AbsoluteFill>
  );
};
