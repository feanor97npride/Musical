// Self-check do tamanho da legenda: palavra curta fica no tamanho base, palavra longa encolhe até caber. Rode com npm test.
import { countLines, fitSize, fitVerse, titleBottom } from "../src/fit.ts";

const check = (ok: boolean, message: string) => {
  if (!ok) throw new Error(message);
};

check(fitSize(["oi"], 88, 1080) === 88, "palavra curta deve ficar no tamanho base");
check(fitSize([], 88, 1080) === 88, "sem palavras deve ficar no tamanho base");
const longa = fitSize(["a".repeat(20)], 88, 1080);
check(longa < 88 && longa > 0, "palavra de 20 letras deve encolher");
check(longa * 0.8 * 20 <= 1080 - 160, "palavra de 20 letras deve caber na área segura");
check(fitSize(["a"], 88, 5000) === 88, "nunca passa do tamanho base");
check(fitSize(["a".repeat(14), "oi"], 88, 1080) < 88, "a palavra mais longa da linha define o tamanho");

// verso comum fica em 88 px nos dois formatos; verso enorme encolhe até caber na área segura
const verse = "Quando a noite cai eu volto a lembrar do teu olhar".split(" ");
const huge = Array.from({ length: 88 }, () => "palavra");
for (const [width, height] of [[1080, 1920], [1920, 1080]]) {
  check(fitVerse(verse, width, height).size === 88, "verso comum deve ficar em 88 px");
  const { size, top } = fitVerse(huge, width, height);
  const used = countLines(huge, size, width - 160) * size * 1.25;
  check(size < 88 && used <= height * 0.78 - top, "verso enorme deve caber na área segura");
}

// com o título na tela, o verso que bateria nele desce para baixo do título; o curto não se mexe
const below = titleBottom("Uma música com um título bem comprido", 1080, 1920);
check(below > 1920 * 0.12, "o título ocupa espaço abaixo da margem");
check(fitVerse(["oi"], 1080, 1920, below).top === 1920 * 0.12, "verso curto não muda de lugar");
const long = Array.from({ length: 40 }, () => "palavra");
const moved = fitVerse(long, 1080, 1920, below);
check(moved.top === below, "verso longo começa abaixo do título");
check(countLines(long, moved.size, 920) * moved.size * 1.25 <= 1920 * 0.78 - below, "e cabe no espaço que sobra");
