// Fundo com o vídeo enviado pelo usuário: já cortado no formato, sem som (a música vem do áudio).
// Num corte, começa no mesmo ponto da música, para a imagem acompanhar o som.
import { AbsoluteFill, OffthreadVideo, staticFile, useVideoConfig } from "remotion";

export const VideoBackground: React.FC<{ file: string; start: number }> = ({ file, start }) => {
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <OffthreadVideo src={staticFile(file)} muted trimBefore={start > 0 ? Math.round(start * fps) : undefined}
        style={{ width: "100%", height: "100%", objectFit: "cover" }} />
    </AbsoluteFill>
  );
};
