// Full-corpus renderer sweep through the compressed package reader.
// Renders every symbol unit/body-style group and every footprint once.
import fs from 'node:fs/promises';
import path from 'node:path';
import {openCompressedCatalogNode} from '../../../packages/authoring/compressed-catalog-node.mjs';
import {renderLibraryObject} from '../../../packages/renderer/dist/index.js';

const [packageDir, outPath] = process.argv.slice(2);
if (!packageDir || !outPath) throw new Error('usage: node renderer_sweep.mjs PACKAGE OUT_JSON');

const started = performance.now();
const catalog = await openCompressedCatalogNode(packageDir);
const search = await catalog.searchIndex();
const fields = new Map(search.fields.map((field, index) => [field, index]));
const records = search.records.map(row => ({
  id: row[fields.get('id')],
  kind: row[fields.get('kind')],
  library: row[fields.get('library')],
  locator: row[fields.get('locator')],
  pin_count: row[fields.get('pin_count')],
}));

const byLocator = new Map();
for (const record of records) {
  if (!byLocator.has(record.locator)) byLocator.set(record.locator, []);
  byLocator.get(record.locator).push(record);
}

const report = {
  schema: 'library-renderer-sweep/1',
  package_id: catalog.manifest.package_id,
  catalog_id: catalog.manifest.catalog_id,
  objects: records.length,
  symbols: 0,
  footprints: 0,
  symbol_views: 0,
  footprint_views: 0,
  warnings: {},
  errors: [],
  nan_or_undefined: [],
  unsafe_markup: [],
  count_mismatches: [],
  bounds_errors: [],
  slowest: [],
};

function validateSvg(record, unit, style, result) {
  const svg = result.svg;
  if (typeof svg !== 'string' || !svg.startsWith('<svg') || !svg.endsWith('</svg>')) {
    report.errors.push({id: record.id, unit, style, error: 'invalid SVG envelope'});
    return;
  }
  if (/\b(?:NaN|Infinity|undefined)\b/.test(svg)) report.nan_or_undefined.push({id: record.id, unit, style});
  if (/<script\b|\son[a-z]+\s*=|javascript:/i.test(svg)) report.unsafe_markup.push({id: record.id, unit, style});
  if (!Array.isArray(result.bounds) || result.bounds.length !== 4 || result.bounds.some(value => !Number.isFinite(value))) {
    report.bounds_errors.push({id: record.id, unit, style, bounds: result.bounds});
  }
  for (const warning of result.warnings) report.warnings[warning] = (report.warnings[warning] || 0) + 1;
}

for (const [locator, items] of byLocator) {
  for (const record of items) {
    const objectStarted = performance.now();
    try {
      const object = await catalog.object(record.kind, record.id);
      if (object.kind !== record.kind || object.id !== record.id) throw new Error('object identity mismatch');
      if (record.kind === 'symbol') {
        report.symbols++;
        const groups = object.geometry?.groups || [];
        if (!groups.length) throw new Error('symbol has no geometry groups');
        const units = Array.from({length: Math.max(1, Number(object.metadata?.unit_count) || 1)}, (_, index) => index + 1);
        const styles = object.metadata?.body_styles?.length ? object.metadata.body_styles : [1];
        for (const unit of units) {
          for (const style of styles) {
            const result = renderLibraryObject(object, {unit, style, showFields: true});
            report.symbol_views++;
            validateSvg(record, unit, style, result);
          }
        }
        const pins = Number(object.metadata?.pin_count || 0);
        if (pins !== Number(record.pin_count)) report.count_mismatches.push({id: record.id, expected: record.pin_count, actual: pins, field: 'pins'});
      } else {
        report.footprints++;
        const result = renderLibraryObject(object, {showPadNumbers: true});
        report.footprint_views++;
        validateSvg(record, 0, 0, result);
        const pads = Number(object.metadata?.electrical_pad_count || 0);
        if (pads !== Number(record.pin_count)) report.count_mismatches.push({id: record.id, expected: record.pin_count, actual: pads, field: 'pads'});
      }
    } catch (error) {
      if (report.errors.length < 200) report.errors.push({id: record.id, locator, error: String(error?.stack || error)});
    }
    const elapsed = performance.now() - objectStarted;
    if (report.slowest.length < 20 || elapsed > report.slowest[report.slowest.length - 1].ms) {
      report.slowest.push({id: record.id, ms: Math.round(elapsed * 10) / 10});
      report.slowest.sort((a, b) => b.ms - a.ms);
      report.slowest.length = Math.min(report.slowest.length, 20);
    }
  }
}

report.elapsed_seconds = Math.round((performance.now() - started) / 100) / 10;
report.memory = process.memoryUsage();
report.status = report.errors.length || report.nan_or_undefined.length || report.unsafe_markup.length || report.count_mismatches.length || report.bounds_errors.length ? 'failed' : 'complete';
await fs.mkdir(path.dirname(outPath), {recursive: true});
await fs.writeFile(outPath, JSON.stringify(report, null, 1) + '\n', 'utf8');
console.log(JSON.stringify({status: report.status, objects: report.objects, symbols: report.symbols, footprints: report.footprints, symbol_views: report.symbol_views, footprint_views: report.footprint_views, errors: report.errors.length, nan_or_undefined: report.nan_or_undefined.length, unsafe_markup: report.unsafe_markup.length, count_mismatches: report.count_mismatches.length, bounds_errors: report.bounds_errors.length, warnings: Object.keys(report.warnings).length, warning_total: Object.values(report.warnings).reduce((a, b) => a + b, 0), elapsed_seconds: report.elapsed_seconds, rss_bytes: report.memory.rss}, null, 2));
if (report.status !== 'complete') process.exitCode = 2;
