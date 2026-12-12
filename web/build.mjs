// Bundles the front end into three self-contained pages under ../harness/static.
// The chat apps load the embedded views as single HTML documents with no outside
// requests, so scripts and styles are written into the page itself.
import { build } from "esbuild";
import { mkdir, readFile, writeFile } from "node:fs/promises";

const out = new URL("../harness/static/", import.meta.url);
await mkdir(out, { recursive: true });
const css = await readFile(new URL("./src/styles.css", import.meta.url), "utf8");

async function bundle(entry) {
  const result = await build({
    entryPoints: [new URL(`./src/${entry}`, import.meta.url).pathname],
    bundle: true,
    format: "iife",
    minify: true,
    target: ["es2020", "safari15"],
    write: false,
    legalComments: "none",
  });
  // A literal "</script" inside the bundle would end the script element early.
  return result.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
}

function page({ title, script, head = "" }) {
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>${title}</title>
${head}<style>${css}</style>
</head>
<body>
<div id="app"></div>
<script>${script}</script>
</body>
</html>
`;
}

const siteHead = `<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Studio probe">
<link rel="manifest" href="/static/manifest.webmanifest">
`;

const pages = [
  ["editor.html", { title: "Author Studio probe editor", script: await bundle("embedded.js") }],
  ["review.html", { title: "Author Studio probe review card", script: await bundle("review.js") }],
  ["site.html", { title: "Author Studio probe", script: await bundle("site.js"), head: siteHead }],
];
for (const [name, options] of pages) {
  const html = page(options);
  await writeFile(new URL(name, out), html);
  console.log(`${name}: ${(html.length / 1024).toFixed(0)} KB`);
}
await writeFile(
  new URL("manifest.webmanifest", out),
  JSON.stringify({ name: "Author Studio probe", short_name: "Studio probe", start_url: "/", display: "standalone", background_color: "#ffffff", theme_color: "#ffffff" }, null, 1),
);
