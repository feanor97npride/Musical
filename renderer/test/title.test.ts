// Self-check do título: entra, fica e some nos primeiros TITLE_SECONDS do vídeo. Rode com npm test.
import { TITLE_SECONDS, titleAlpha } from "../src/timing.ts";

const close = (actual: number, expected: number) => {
  if (Math.abs(actual - expected) > 1e-9)
    throw new Error(`esperado ${expected}, veio ${actual}`);
};

close(titleAlpha(0), 0); // começo: invisível
close(titleAlpha(0.25), 0.5); // entrando
close(titleAlpha(1), 1); // na tela
close(titleAlpha(TITLE_SECONDS - 0.25), 0.5); // saindo
close(titleAlpha(TITLE_SECONDS), 0); // sumiu
close(titleAlpha(TITLE_SECONDS + 5), 0); // depois do título: nunca volta
