// Fonte do tema. Os arquivos vêm junto com o projeto (src/fonts), então o render não precisa de internet.
// Sem tema, usa Inter. Se um arquivo não abrir, o texto sai na fonte sem serifa do computador.
import { continueRender, delayRender } from "remotion";
import interLatin from "./fonts/inter-latin.woff2";
import interExt from "./fonts/inter-latin-ext.woff2";
import bebasLatin from "./fonts/bebas-neue-latin.woff2";
import bebasExt from "./fonts/bebas-neue-latin-ext.woff2";
import playfairLatin from "./fonts/playfair-display-latin.woff2";
import playfairExt from "./fonts/playfair-display-latin-ext.woff2";
import poppinsLatin from "./fonts/poppins-latin.woff2";
import poppinsExt from "./fonts/poppins-latin-ext.woff2";
import montserratLatin from "./fonts/montserrat-latin.woff2";
import montserratExt from "./fonts/montserrat-latin-ext.woff2";
import type { FontSpec } from "./types";

// Faixas de letras de cada arquivo, as mesmas do Google Fonts.
const RANGES = [
  "U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD",
  "U+0100-02BA, U+02BD-02C5, U+02C7-02CC, U+02CE-02D7, U+02DD-02FF, U+0304, U+0308, U+0329, U+1D00-1DBF, U+1E00-1E9F, U+1EF2-1EFF, U+2020, U+20A0-20AB, U+20AD-20C4, U+2113, U+2C60-2C7F, U+A720-A7FF",
];

// Cada fonte traz só o peso que o texto usa.
const FONTS: Record<string, { weight: number; urls: string[] }> = {
  Inter: { weight: 700, urls: [interLatin, interExt] },
  "Bebas Neue": { weight: 400, urls: [bebasLatin, bebasExt] },
  "Playfair Display": { weight: 700, urls: [playfairLatin, playfairExt] },
  Poppins: { weight: 700, urls: [poppinsLatin, poppinsExt] },
  Montserrat: { weight: 700, urls: [montserratLatin, montserratExt] },
};

const loaded = new Set<string>();

const load = (family: string): void => {
  if (loaded.has(family)) return;
  loaded.add(family);
  const { weight, urls } = FONTS[family];
  urls.forEach((url, index) => {
    const handle = delayRender(`Carregando a fonte ${family}`);
    new FontFace(family, `url(${url})`, { weight: String(weight), unicodeRange: RANGES[index] })
      .load()
      .then((face) => document.fonts.add(face))
      .catch((error) => console.warn(`aviso: a fonte ${family} não carregou`, error))
      .finally(() => continueRender(handle));
  });
};

export const fontFor = (name: string | null | undefined): FontSpec => {
  const family = name && name in FONTS ? name : "Inter";
  load(family);
  return { fontFamily: `"${family}", sans-serif`, fontWeight: FONTS[family].weight };
};
