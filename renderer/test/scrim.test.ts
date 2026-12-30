// Self-check do escurecimento: paleta escura não muda, paleta clara escurece o suficiente. Rode com npm test.
import { luminance, scrimAlpha } from "../src/scrim.ts";

const check = (ok: boolean, message: string) => {
  if (!ok) throw new Error(message);
};

check(scrimAlpha("gradient", ["#111111", "#1E1E24", "#3A3A44"]) === 0, "paleta escura fica como está");
const light = scrimAlpha("gradient", ["#F6D365", "#FDE9B8", "#FFF6DC"]);
check(light >= 0.5 && light <= 0.65, "paleta clara escurece bastante");
check(luminance([255, 246, 220].map((c) => c * (1 - light))) <= 0.19, "o amarelo passa de 3:1 sobre a cor mais clara");
check(scrimAlpha("solid", ["#111111", "#FFFFFF", "#FFFFFF"]) === 0, "sólido só usa a primeira cor");
check(scrimAlpha("solid", ["#FFF", "#000", "#000"]) > 0.4, "cor curta (#RGB) também é lida");
check(scrimAlpha("aurora", ["#000", "#000", "#000", "#000", "#FFF"]) === 0, "a aurora ignora a quinta cor");
check(scrimAlpha("image", ["#FFFFFF"]) === 0, "imagem já tem a própria camada");
check(scrimAlpha("video", ["#000000"]) === 0.4, "vídeo sempre escurece");
check(scrimAlpha("sunrise", ["#000000", "#111111", "#222222"]) === 0.3, "o sol pede um mínimo");
