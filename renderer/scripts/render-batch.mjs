// Renderiza vários cortes numa só execução: um bundle para todos os cortes.
// Uso: npm run render-batch -- <manifesto.json> (lista de {props, video, finalProps, finalVideo}, ver engine/render.py)
// BROWSER_EXECUTABLE e RENDER_CONCURRENCY valem como no render.mjs.
import { mkdtemp, readdir, readFile, rename, rm, stat } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { bundle } from "@remotion/bundler";
import { renderMedia, selectComposition } from "@remotion/renderer";

const [manifestPath] = process.argv.slice(2);
if (!manifestPath) {
  console.error("uso: npm run render-batch -- <manifesto.json>");
  process.exit(1);
}
const manifest = JSON.parse(await readFile(manifestPath, "utf-8"));
const concurrency = process.env.RENDER_CONCURRENCY ? Number(process.env.RENDER_CONCURRENCY) : null;
// cada bundle copia renderer/public inteiro: vai para uma pasta nossa, apagada no fim
const PREFIX = "lyric-video-bundle-";
const remove = (dir) => rm(dir, { recursive: true, force: true, maxRetries: 3 });
// sobras de renders cortados no meio (cancelar, fechar a janela): só as nossas, com mais de 1 dia
for (const name of await readdir(tmpdir())) {
  if (!name.startsWith(PREFIX)) continue;
  const dir = join(tmpdir(), name);
  const info = await stat(dir).catch(() => null);
  if (info && Date.now() - info.mtimeMs > 24 * 60 * 60 * 1000) await remove(dir).catch(() => {});
}
const bundleDir = await mkdtemp(join(tmpdir(), PREFIX));
const browserExecutable = process.env.BROWSER_EXECUTABLE || null;
try {
  const serveUrl = await bundle({ entryPoint: resolve("src/index.ts"), outDir: bundleDir });
  // primeiro todos os trechos: o total de quadros do lote é o que a barra da web usa
  const plan = [];
  for (const job of manifest) {
    const inputProps = JSON.parse(await readFile(job.props, "utf-8"));
    const composition = await selectComposition({ serveUrl, id: "LyricVideo", inputProps, browserExecutable });
    plan.push({ ...job, inputProps, composition });
  }
  const total = plan.reduce((sum, job) => sum + job.composition.durationInFrames, 0);
  let done = 0;
  for (const job of plan) {
    // sem navegador compartilhado: cada render abre o seu, como o CLI (o compartilhado ficou mais lento na medição, ver docs/TESTES.md)
    await renderMedia({
      composition: job.composition,
      serveUrl,
      inputProps: job.inputProps,
      codec: "h264",
      // formato final já no render: a cópia para postar só remuxa, sem recodificar (engine/export.py)
      pixelFormat: "yuv420p",
      colorSpace: "bt709",
      crf: 23,
      encodingMaxRate: "8M",
      encodingBufferSize: "16M",
      audioBitrate: "128k",
      outputLocation: job.video,
      overwrite: true,
      browserExecutable,
      concurrency,
      onProgress: ({ renderedFrames }) => console.log(`Rendered ${done + renderedFrames}/${total}`),
    });
    done += job.composition.durationInFrames;
    // vídeo antes do props: se cair no meio, a próxima rodada refaz (mesma ordem de sempre)
    await rename(job.video, job.finalVideo);
    await rename(job.props, job.finalProps);
  }
} finally {
  await remove(bundleDir).catch(() => {});
}
