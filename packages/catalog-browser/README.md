# Static catalog browser

A no-build, browser-native ES module site for a `kicad-scene-library-package/1`
catalog. It uses the compressed catalog reader from `packages/authoring`, the
renderer from `packages/renderer/dist`, and `brotli-dec-wasm` only when native
Brotli decompression is unavailable.

## Build

```powershell
node packages/catalog-browser/build.mjs `
  --package outputs/package-q9-shard4096 `
  --out outputs/catalog-site/public `
  --catalog-version kicad-10.0.8
```

The build copies the browser modules, renderer, WASM decoder, license files,
catalog, and writes `catalog/latest.json`, `.nojekyll` and the GitHub Pages
workflow. The output directory is a complete static site.

## Local test

```powershell
python -m http.server 8137 --bind 127.0.0.1 --directory outputs/catalog-site/public
```

Open `http://127.0.0.1:8137/`. The browser fetches only `latest.json`, the
package manifest and the compressed search index on first load. Selecting a
result fetches its library or shard.

[Historical browser test](https://github.com/Sovichea/kicad-scene/blob/763074c41009474c68cbe4b74331b8c760f1caef/experiments/library-packaging/scripts/browser_test.mjs) uses headless Chrome to
verify search, pagination, detail rendering, native export controls, mobile
layout, request counts and console errors. It writes `network-report.json` and
desktop/mobile screenshots next to the given output directory.

## Files

- `index.html`, `styles.css`, `app.js`: interface and interaction.
- `decoder.js`: native `DecompressionStream('brotli')` with WASM fallback.
- `build.mjs`: deterministic site assembly.
- `legal/`: attribution, KiCad license and third-party notices copied into the
  distribution.
- `vendor/brotli-dec-wasm/`: vendored decoder and its licenses.

## Limits

The page is a catalog and geometry preview, not a KiCad editor or native visual
parity claim. Search is lexical and deterministic. The site has no backend,
database, vector index or full-catalog download.
