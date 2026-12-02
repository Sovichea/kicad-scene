// Corpus validation, not a bulk SVG generator. Run only on verified local catalogs.
import fs from 'node:fs';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { renderLibraryObject } from '../packages/renderer/dist/index.js';

const [output, reportPath] = process.argv.slice(2);
if (!output || !reportPath) throw new Error('usage: node tools/check_library_rendering.mjs OUTPUT REPORT.json');
const root = path.resolve(output, 'api/v1');
const read = rel => {
  const p = path.resolve(root, rel);
  if (!p.startsWith(root + path.sep)) throw new Error('escaping catalog path');
  return JSON.parse(fs.readFileSync(p, 'utf8'));
};
const manifest = read('manifest.json');
const result = {catalog_id: manifest.catalog_id, counts: {}, warnings: {}, warning_examples: [], errors: [], error_count: 0, elapsed_seconds: 0, render_seconds: 0};
const start = performance.now();
for (const kind of ['symbols', 'footprints']) {
  const counts = result.counts[kind] = {objects: 0, views: 0, warning_views: 0, failed_views: 0};
  for (const lib of read(manifest.indexes[kind].path).libraries) {
    for (const rec of read(lib.path).items) {
      const obj = read(rec.path);
      counts.objects++;
      const views = obj.kind === 'symbol'
        ? Array.from({length: obj.metadata.unit_count}, (_, i) => obj.metadata.body_styles.map(style => ({unit: i + 1, style, showFields: false}))).flat()
        : [{showFields: false}];
      for (const options of views) {
        counts.views++;
        try {
          const t = performance.now();
          const r = renderLibraryObject(obj, options);
          result.render_seconds += (performance.now() - t) / 1000;
          if (!r.svg.startsWith('<svg') || !r.svg.endsWith('</svg>') || r.bounds.length !== 4 || !r.bounds.every(Number.isFinite) || r.bounds[2] <= r.bounds[0] || r.bounds[3] <= r.bounds[1]) throw new Error('invalid SVG envelope or bounds');
          if (r.warnings.length) counts.warning_views++;
          for (const warning of new Set(r.warnings)) {
            // Bound report size; detailed examples retain original message.
            const category = String(warning).split(':')[0].slice(0, 100);
            result.warnings[category] = (result.warnings[category] || 0) + 1;
            if (result.warning_examples.length < 40) result.warning_examples.push({id: obj.id, options, warning});
          }
        } catch (e) {
          counts.failed_views++;
          result.error_count++;
          if (result.errors.length < 100) result.errors.push({id: obj.id, options, error: String(e)});
        }
      }
    }
    console.log(kind + ': ' + lib.id + ' (' + lib.count + ' objects)');
  }
}
result.elapsed_seconds = (performance.now() - start) / 1000;
fs.writeFileSync(reportPath, JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result, null, 2));
process.exitCode = result.error_count ? 1 : 0;
