// Self-check da animação da imagem: começa sem deslocamento, termina em zoom 1,14 e o deslocamento fica dentro da folga. Rode com npm test.
import { transformAt } from "../src/image.ts";

const check = (ok: boolean, message: string) => {
  if (!ok) throw new Error(message);
};
const close = (a: number, b: number) => Math.abs(a - b) < 1e-9;

const start = transformAt(0, 300);
check(close(start.scale, 1.06) && close(start.x, 0) && close(start.y, 1.5), "início: zoom 1,06 e deslocamento inicial");
check(close(transformAt(300, 300).scale, 1.14), "fim: zoom 1,14");
check(close(transformAt(-5, 300).scale, 1.06) && close(transformAt(900, 300).scale, 1.14), "frame fora do vídeo deve ser cortado");
check(transformAt(10, 300).scale < transformAt(150, 300).scale && transformAt(150, 300).scale < transformAt(290, 300).scale,
  "zoom deve crescer sempre");
for (let frame = 0; frame <= 300; frame += 1) {
  const t = transformAt(frame, 300);
  const slack = (t.scale - 1) * 50; // sobra de cada lado, em % da tela
  check(Math.abs(t.x) <= slack && Math.abs(t.y) <= slack, `apareceria faixa preta no frame ${frame}`);
}
check(Number.isFinite(transformAt(0, 0).scale), "duração zero não pode dar NaN");
