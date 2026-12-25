// Quanto escurecer o fundo para a legenda branca e amarela continuar legível. Sem Remotion, para ser testável.
const LIMIT = 0.19; // luminância máxima atrás do texto: contraste 3:1 com o amarelo (texto grande)
const GLOW = 1.15; // refrão e batida clareiam o fundo até cerca de 15%
const MAX = 0.65;

// #RGB, #RGBA, #RRGGBB ou #RRGGBBAA -> canais de 0 a 255 (a transparência é ignorada)
const channels = (hex: string): number[] => {
  const raw = hex.slice(1);
  const size = raw.length <= 4 ? 1 : 2;
  return [0, 1, 2].map((i) => parseInt(raw.slice(i * size, (i + 1) * size).repeat(3 - size), 16));
};

export const luminance = (rgb: number[]): number => {
  const [r, g, b] = rgb.map((c) => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

const needed = (hex: string): number => {
  const rgb = channels(hex).map((c) => Math.min(255, c * GLOW));
  let alpha = 0;
  while (alpha < MAX && luminance(rgb.map((c) => c * (1 - alpha))) > LIMIT) alpha += 0.05;
  return Math.round(alpha * 100) / 100;
};

// opacidade do preto por tipo de fundo. "image" já tem a própria camada; no vídeo não dá para saber as cores.
export const scrimAlpha = (kind: string, palette: string[]): number => {
  if (kind === "image") return 0;
  if (kind === "video") return 0.4;
  if (kind === "solid") return needed(palette[0]);
  // a aurora só desenha as 4 primeiras cores: a quinta não pede escurecimento
  const alpha = Math.max(...(kind.startsWith("aurora") ? palette.slice(0, 4) : palette).map(needed));
  return kind === "sunrise" ? Math.max(alpha, 0.3) : alpha; // o sol é claro em qualquer paleta
};
