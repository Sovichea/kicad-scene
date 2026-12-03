#!/usr/bin/env node
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '../..');
const args = new Map();
for (let index = 2; index < process.argv.length; index += 2) args.set(process.argv[index], process.argv[index + 1]);
const packageDir = args.get('--package');
const outDir = args.get('--out');
const catalogVersion = args.get('--catalog-version') || 'kicad-10.0.8';
if (!packageDir || !outDir) throw new Error('usage: node build.mjs --package DIR --out DIR [--catalog-version SLUG]');

async function copy(from, to) {
  await fs.mkdir(path.dirname(to), {recursive: true});
  await fs.copyFile(from, to);
}

async function copyTree(from, to) {
  const entries = await fs.readdir(from, {withFileTypes: true});
  await fs.mkdir(to, {recursive: true});
  for (const entry of entries) {
    const source = path.join(from, entry.name);
    const target = path.join(to, entry.name);
    if (entry.isDirectory()) await copyTree(source, target);
    else if (entry.isFile()) await copy(source, target);
  }
}

await fs.rm(outDir, {recursive: true, force: true});
await fs.mkdir(path.join(outDir, 'assets', 'licenses'), {recursive: true});
await copy(path.join(here, 'index.html'), path.join(outDir, 'index.html'));
await copy(path.join(here, 'styles.css'), path.join(outDir, 'assets', 'styles.css'));
await copy(path.join(here, 'favicon.svg'), path.join(outDir, 'assets', 'favicon.svg'));
await copy(path.join(here, 'app.js'), path.join(outDir, 'assets', 'app.js'));
await copy(path.join(here, 'decoder.js'), path.join(outDir, 'assets', 'decoder.js'));
await copy(path.join(repo, 'packages', 'authoring', 'compressed-catalog.mjs'), path.join(outDir, 'assets', 'compressed-catalog.js'));
const nodeReader = await fs.readFile(path.join(repo, 'packages', 'authoring', 'compressed-catalog-node.mjs'), 'utf8');
await fs.writeFile(path.join(outDir, 'assets', 'compressed-catalog-node.js'), nodeReader.replace("'./compressed-catalog.mjs'", "'./compressed-catalog.js'"), 'utf8');
await copy(path.join(repo, 'packages', 'authoring', 'catalog-search.mjs'), path.join(outDir, 'assets', 'catalog-search.js'));
await copy(path.join(repo, 'packages', 'renderer', 'dist', 'index.js'), path.join(outDir, 'assets', 'renderer.js'));
await copy(path.join(here, 'vendor', 'brotli-dec-wasm', 'brotli_dec_wasm.js'), path.join(outDir, 'assets', 'brotli_dec_wasm.js'));
await copy(path.join(here, 'vendor', 'brotli-dec-wasm', 'brotli_dec_wasm_bg.wasm'), path.join(outDir, 'assets', 'brotli_dec_wasm_bg.wasm'));
await copy(path.join(here, 'vendor', 'brotli-dec-wasm', 'LICENSE-Apache.txt'), path.join(outDir, 'assets', 'licenses', 'brotli-dec-wasm-LICENSE-Apache.txt'));
await copy(path.join(here, 'vendor', 'brotli-dec-wasm', 'LICENSE-MIT.txt'), path.join(outDir, 'assets', 'licenses', 'brotli-dec-wasm-LICENSE-MIT.txt'));
await copy(path.join(repo, 'LICENSE'), path.join(outDir, 'LICENSE'));
for (const name of ['README.md', 'ATTRIBUTION.md', 'KICAD-LIBRARIES-LICENSE.md', 'THIRD-PARTY-NOTICES.md']) {
  await copy(path.join(here, 'legal', name), path.join(outDir, name));
}
const catalogRoot = path.join(outDir, 'catalog', 'v1', catalogVersion);
await copyTree(packageDir, catalogRoot);
const manifest = JSON.parse(await fs.readFile(path.join(packageDir, 'manifest.json'), 'utf8'));
const latest = {
  schema: 'kicad-scene-library-latest/1',
  catalog: `v1/${catalogVersion}/manifest.json`,
  catalog_id: manifest.catalog_id,
  package_id: manifest.package_id,
  source_version: manifest.source_version,
  counts: manifest.counts,
};
await fs.writeFile(path.join(outDir, 'catalog', 'latest.json'), JSON.stringify(latest, null, 1) + '\n', 'utf8');
await fs.writeFile(path.join(outDir, '.nojekyll'), '', 'utf8');
await fs.mkdir(path.join(outDir, '.github', 'workflows'), {recursive: true});
await fs.writeFile(path.join(outDir, '.github', 'workflows', 'pages.yml'), `name: Deploy catalog
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: true
jobs:
  deploy:
    environment:
      name: github-pages
      url: \${{ steps.deployment.outputs.page_url }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Stage static files
        run: |
          mkdir _site
          cp -r index.html assets catalog LICENSE README.md ATTRIBUTION.md KICAD-LIBRARIES-LICENSE.md THIRD-PARTY-NOTICES.md .nojekyll _site/
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: _site
      - id: deployment
        uses: actions/deploy-pages@v4
`, 'utf8');
const checksums = [];
for (const entry of await fs.readdir(catalogRoot, {recursive: true, withFileTypes: true})) {
  if (!entry.isFile()) continue;
  const full = path.join(entry.parentPath || entry.path, entry.name);
  const relative = path.relative(catalogRoot, full).split(path.sep).join('/');
  const data = await fs.readFile(full);
  const hash = await crypto.subtle.digest('SHA-256', data);
  checksums.push(Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('') + '  ' + relative);
}
await fs.writeFile(path.join(catalogRoot, 'SHA256SUMS'), checksums.sort().join('\n') + '\n', 'utf8');
console.log(JSON.stringify({status: 'built', out: path.resolve(outDir), catalog: `v1/${catalogVersion}`, package_id: manifest.package_id, files: checksums.length}, null, 2));
