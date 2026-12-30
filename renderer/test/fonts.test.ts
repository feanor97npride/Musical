// Self-check das fontes: o render não pode depender da internet, então os arquivos vêm junto. Rode com npm test.
import { existsSync, readFileSync } from "node:fs";

const source = readFileSync(new URL("../src/fonts.ts", import.meta.url), "utf-8");

const check = (ok: boolean, message: string) => {
  if (!ok) throw new Error(message);
};

check(!/google-fonts|https?:/.test(source), "fonts.ts não pode buscar fonte na internet");
const files = [...source.matchAll(/from "(\.\/fonts\/[^"]+\.woff2)"/g)].map((match) => match[1]);
check(files.length === 10, "são 5 fontes, cada uma com latin e latin-ext");
for (const file of files) check(existsSync(new URL(`../src/${file.slice(2)}`, import.meta.url)), `falta o arquivo ${file}`);
