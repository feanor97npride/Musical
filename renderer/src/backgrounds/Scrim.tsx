// Camada preta entre o fundo e o texto; a força vem de scrim.ts.
import { AbsoluteFill } from "remotion";
import { scrimAlpha } from "../scrim";

export const Scrim: React.FC<{ kind: string; palette: string[] }> = ({ kind, palette }) => {
  const alpha = scrimAlpha(kind, palette);
  return alpha > 0 ? <AbsoluteFill style={{ backgroundColor: `rgba(0, 0, 0, ${alpha})` }} /> : null;
};
