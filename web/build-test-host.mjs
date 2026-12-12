// Builds the test-only host page used by tests/test_embedded.py.
import { build } from "esbuild";
import { mkdir, writeFile } from "node:fs/promises";

const result = await build({
  entryPoints: [new URL("./test-host.js", import.meta.url).pathname],
  bundle: true,
  format: "iife",
  minify: true,
  target: ["es2020"],
  write: false,
  legalComments: "none",
});
const script = result.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
const out = new URL("./dist-test/", import.meta.url);
await mkdir(out, { recursive: true });
await writeFile(new URL("host.html", out), `<!doctype html><html><head><meta charset="utf-8"><title>Probe test host</title><style>body{margin:0;font-family:sans-serif}</style></head><body><script>${script}</script></body></html>`);
console.log("dist-test/host.html written");
