// Título da música no alto da tela: a opacidade vem de quem chama (começo do vídeo ou capa fixa).
import { titleSize } from "./fit";
import type { FontSpec } from "./types";

type Props = { title: string; font: FontSpec; alpha: number };

// shortcut: tamanho fixo em dois níveis; título muito longo pode passar de 3 linhas, subir se acontecer
export const TitleCard: React.FC<Props> = ({ title, font, alpha }) => (
  <div
    style={{
      position: "absolute",
      top: "12%",
      left: "6%",
      right: "6%",
      textAlign: "center",
      fontFamily: font.fontFamily,
      fontWeight: font.fontWeight,
      fontSize: titleSize(title),
      lineHeight: 1.05,
      color: "#fff",
      textShadow: "0 4px 24px rgba(0, 0, 0, 0.6)",
      overflowWrap: "anywhere",
      opacity: alpha,
    }}
  >
    {title}
  </div>
);
