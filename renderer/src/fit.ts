// Tamanho da legenda para caber na área segura, na largura e na altura. Sem Remotion, para ser testável.
// 0,8 em por letra é a estimativa conservadora do OneWord; a margem lateral é a do SafeArea.
const SIDE_MARGIN = 80;
export const SAFE_TOP = 0.12;
export const SAFE_BOTTOM = 0.22;

export const fitSize = (words: string[], base: number, frameWidth: number, emPerChar = 0.8): number => {
  const longest = Math.max(1, ...words.map((word) => word.length));
  const maxWidth = frameWidth - 2 * SIDE_MARGIN;
  return Math.min(base, Math.floor(maxWidth / (longest * emPerChar)));
};

// Para contar linhas vale a largura média de uma letra: com 0,8 um verso comum encolheria à toa.
const EM_PER_LETTER = 0.6;
const EM_PER_SPACE = 0.3;

// Quantas linhas o texto ocupa, quebrando entre palavras como o navegador.
export const countLines = (words: string[], size: number, maxWidth: number): number => {
  let lines = 1;
  let used = 0;
  for (const word of words) {
    const width = word.length * EM_PER_LETTER * size;
    const next = used === 0 ? width : used + EM_PER_SPACE * size + width;
    if (next > maxWidth && used > 0) {
      lines += 1;
      used = width;
    } else used = next;
  }
  return lines;
};

export const titleSize = (title: string): number => (title.length > 40 ? 64 : 96);

// Onde o título termina, em px (o TitleCard começa em SAFE_TOP e tem 6% de margem de cada lado), com uma folga.
export const titleBottom = (title: string, width: number, height: number): number => {
  const size = titleSize(title);
  return height * SAFE_TOP + countLines(title.split(" "), size, width * 0.88) * size * 1.05 + 24;
};

// Tamanho e topo do verso inteiro. `below` é o fim do título, quando ele está na tela junto com o verso.
export const fitVerse = (words: string[], width: number, height: number, below = 0): { size: number; top: number } => {
  const bottom = height * (1 - SAFE_BOTTOM);
  const blockHeight = (size: number) => countLines(words, size, width - 2 * SIDE_MARGIN) * size * 1.25;
  const shrink = (size: number, room: number): number => (size > 24 && blockHeight(size) > room ? shrink(size - 2, room) : size);
  let top = height * SAFE_TOP;
  let size = shrink(fitSize(words, 88, width), bottom - top);
  // o verso fica centrado na área: só desce quando o começo dele passaria por cima do título
  if ((top + bottom - blockHeight(size)) / 2 < below) {
    top = below;
    size = shrink(size, bottom - top);
  }
  return { size, top };
};
