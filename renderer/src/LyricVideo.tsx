// Composição LyricVideo: fundo sólido ou gradiente com partículas, e a legenda no estilo escolhido.
import { AbsoluteFill, Audio, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Background } from "./backgrounds/Background";
import { Scrim } from "./backgrounds/Scrim";
import { titleBottom } from "./fit";
import { fontFor } from "./fonts";
import { Highlight } from "./subtitles/Highlight";
import { Karaoke } from "./subtitles/Karaoke";
import { Motion } from "./subtitles/Motion";
import { OneWord } from "./subtitles/OneWord";
import { TitleCard } from "./TitleCard";
import { activeLine, activeWordIndex, beatPulse, chorusWeight, titleAlpha, TITLE_SECONDS } from "./timing";
import type { LyricProps } from "./types";

const SUBTITLES = { highlight: Highlight, oneword: OneWord, karaoke: Karaoke };
export const DEFAULT_PALETTE = ["#111111", "#1B1B3A", "#3A1F4A"];

export const LyricVideo: React.FC<LyricProps> = ({ song, audioFile, style, backgroundFile, clip, title }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames, width, height } = useVideoConfig();
  const t = (clip ? clip.start : 0) + frame / fps; // tempo da música, não do vídeo
  const progress = frame / durationInFrames; // do início ao fim do vídeo: o sol nasce no próprio vídeo, mesmo em corte
  const line = activeLine(song.lines, t);
  const current = line ? activeWordIndex(line, t) : -1;
  const intensity = chorusWeight(song.lines, t);
  const pulse = beatPulse(t, song.audio.bpm, song.audio.beats);
  const palette = song.theme?.palette ?? DEFAULT_PALETTE;
  const Subtitle = SUBTITLES[style.subtitle];
  // verso que aparece enquanto o título está na tela não pode passar por cima dele (vale o verso todo, sem pulo)
  const underTitle = title && line && line.start - (clip ? clip.start : 0) < TITLE_SECONDS;
  const below = underTitle ? titleBottom(title, width, height) : 0;

  return (
    <AbsoluteFill>
      <Background kind={style.background} palette={palette} intensity={intensity} pulse={pulse} progress={progress} file={backgroundFile} start={clip?.start} />
      <Scrim kind={style.background} palette={palette} />
      {style.background === "sunrise" && (
        // o céu do sol clareia perto do horizonte: escurece a base para a legenda branca continuar legível
        <AbsoluteFill style={{ background: "linear-gradient(to bottom, rgba(0, 0, 0, 0) 40%, rgba(0, 0, 0, 0.55) 75%)" }} />
      )}
      {audioFile && (
        <Audio
          src={staticFile(audioFile)}
          trimBefore={clip ? Math.round(clip.start * fps) : undefined}
          durationInFrames={clip ? Math.round((clip.end - clip.start) * fps) : undefined}
        />
      )}
      <Motion line={line} t={t} intensity={intensity}>
        <Subtitle line={line} current={current} t={t} font={fontFor(song.theme?.font)} below={below} />
      </Motion>
      {title && <TitleCard title={title} font={fontFor(song.theme?.font)} alpha={titleAlpha(frame / fps)} />}
    </AbsoluteFill>
  );
};
