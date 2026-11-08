// Capa do vídeo: um quadro da composição Capa. Uso: npm run still -- <props.json> <saida.jpg> <quadro>
// BROWSER_EXECUTABLE (opcional) aponta para um Chrome/headless shell já instalado, como no render.mjs.
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const [props, output, frame] = process.argv.slice(2);
if (!props || !output || frame === undefined) {
  console.error("uso: npm run still -- <props.json> <saida.jpg> <quadro>");
  process.exit(1);
}
const cli = fileURLToPath(new URL("../node_modules/@remotion/cli/remotion-cli.js", import.meta.url));
const browser = process.env.BROWSER_EXECUTABLE ? ["--browser-executable", process.env.BROWSER_EXECUTABLE] : [];
execFileSync(
  process.execPath,
  [cli, "still", "src/index.ts", "Capa", resolve(output), "--props", resolve(props), "--frame", frame,
    "--image-format", "jpeg", "--overwrite", ...browser],
  { stdio: "inherit" },
);
