// Construye el explorador, las animaciones y copia las tipografías: empaqueta site-src/explorador.js con esbuild y
// copia el motor DuckDB-WASM a site/vendor/. Todo se sirve desde el propio
// sitio (sin CDN), con versiones fijadas en package-lock.json.
import { build } from "esbuild";
import { copyFile, mkdir, readFile } from "node:fs/promises";
import { createHash } from "node:crypto";

const DIST = "node_modules/@duckdb/duckdb-wasm/dist";
const OUT = "site/vendor";

await mkdir(`${OUT}/duckdb`, { recursive: true });

await build({
  entryPoints: ["site-src/explorador.js"],
  bundle: true,
  format: "esm",
  target: "es2020",
  minify: true,
  legalComments: "linked",
  outfile: `${OUT}/explorador.js`,
  logLevel: "info",
});

for (const f of ["duckdb-eh.wasm", "duckdb-browser-eh.worker.js"]) {
  await copyFile(`${DIST}/${f}`, `${OUT}/duckdb/${f}`);
}

// Animaciones (anime.js, MIT): se empaqueta solo lo que se usa, servido desde el sitio
await build({
  entryPoints: ["site-src/animaciones.js"],
  bundle: true,
  format: "esm",
  target: "es2020",
  minify: true,
  legalComments: "linked",
  outfile: `${OUT}/anim.js`,
  logLevel: "info",
});

// Tipografías (OFL-1.1), servidas desde el sitio: sin Google Fonts ni terceros
await mkdir(`${OUT}/fonts`, { recursive: true });
for (const [paquete, archivo] of [["space-grotesk", "space-grotesk-latin-wght-normal.woff2"], ["jetbrains-mono", "jetbrains-mono-latin-wght-normal.woff2"]]) {
  const dir = `node_modules/@fontsource-variable/${paquete}`;
  await copyFile(`${dir}/files/${archivo}`, `${OUT}/fonts/${archivo}`);
  await copyFile(`${dir}/LICENSE`, `${OUT}/fonts/LICENSE-${paquete}.txt`);
}

// Registro de lo que se publicó (para auditar qué binarios están en el sitio)
const hash = async (p) => createHash("sha256").update(await readFile(p)).digest("hex");
const pkg = JSON.parse(await readFile("node_modules/@duckdb/duckdb-wasm/package.json", "utf8"));
console.log(`duckdb-wasm ${pkg.version}`);
for (const p of [`${OUT}/explorador.js`, `${OUT}/duckdb/duckdb-eh.wasm`, `${OUT}/duckdb/duckdb-browser-eh.worker.js`, `${OUT}/anim.js`, `${OUT}/fonts/space-grotesk-latin-wght-normal.woff2`, `${OUT}/fonts/jetbrains-mono-latin-wght-normal.woff2`]) {
  console.log(`sha256 ${await hash(p)}  ${p}`);
}
