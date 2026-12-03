import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import fs from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {test} from 'node:test';
import zlib from 'node:zlib';
import {CompressedCatalog, CatalogError, createHttpSource, openCompressedCatalog} from './compressed-catalog.mjs';
import {createSearch} from './catalog-search.mjs';

const here = fileURLToPath(new URL('.', import.meta.url));
const fixture = JSON.parse(execFileSync(process.env.PYTHON || 'python', [`${here}../renderer/tests/fixtures.py`], {encoding: 'utf8'}));
const objects = {Gate: fixture.Gate, Alias: fixture.Alias, Demo: fixture.Demo};
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const canonical = value => {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.keys(value).sort().map(key => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}';
  return JSON.stringify(value);
};
const canonicalFile = value => Buffer.from(canonical(value) + '\n', 'utf8');
const brotli = value => zlib.brotliCompressSync(Buffer.isBuffer(value) ? value : Buffer.from(value));
const descriptor = (path, packed, raw, extra = {}) => ({
  path,
  compressed_bytes: packed.length,
  uncompressed_bytes: raw.length,
  compressed_sha256: sha(packed),
  uncompressed_sha256: sha(raw),
  ...extra,
});

function buildPackage(options = {}) {
  const files = new Map();
  const compression = {algorithm: 'brotli', quality: 9, lgwin: 22, independent_streams: true, shard_bytes: 0, shard_min_bytes: 0};
  const indexes = {};
  const libraries = {symbols: [], footprints: []};
  for (const [kind, names] of [['symbols', ['Gate', 'Alias']], ['footprints', ['Demo']]]) {
    const entries = names.map(name => objects[name]).sort((first, second) => first.id.localeCompare(second.id));
    const path = `${kind}/Test.json.br`;
    const raw = canonicalFile({schema: 'kicad-scene-library-package-library/1', kind, library: 'Test', objects: entries});
    const packed = brotli(raw);
    files.set(path, packed);
    const locators = Object.fromEntries(entries.map(object => [object.id, path]));
    indexes[kind] = descriptor(`${kind}/index.json.br`, ...(() => {
      const indexRaw = canonicalFile({schema: 'kicad-scene-library-package-index/1', kind, catalog_id: options.catalogId || sha(Buffer.from('test-catalog')), libraries: [{name: 'Test', kind, object_count: entries.length, objects: locators, ...descriptor(path, packed, raw)}]});
      const indexPacked = brotli(indexRaw);
      files.set(`${kind}/index.json.br`, indexPacked);
      return [indexPacked, indexRaw];
    })());
    libraries[kind] = [{name: 'Test', kind, object_count: entries.length, ...descriptor(path, packed, raw)}];
  }
  const records = [objects.Gate, objects.Alias, objects.Demo].map(object => [
    object.id,
    object.kind,
    object.metadata?.description || '',
    object.metadata?.keywords || '',
    Number(object.kind === 'footprint' ? object.metadata?.electrical_pad_count || 0 : object.metadata?.pin_count || 0),
    object.metadata?.footprint || '',
    object.library,
    object.kind === 'symbol' ? 'symbols/Test.json.br' : 'footprints/Test.json.br',
    object.name,
  ]).sort((first, second) => first[0].localeCompare(second[0]));
  const searchRaw = canonicalFile({schema: 'kicad-scene-library-package-search/1', catalog_id: sha(Buffer.from('test-catalog')), fields: ['id', 'kind', 'description', 'keywords', 'pin_count', 'footprint', 'library', 'locator', 'name'], records});
  const searchPacked = brotli(searchRaw);
  files.set('search.json.br', searchPacked);
  const provenanceRaw = canonicalFile({schema: 'test-provenance', sources: []});
  const provenancePacked = brotli(provenanceRaw);
  files.set('provenance.json.br', provenancePacked);
  const manifest = {
    schema: 'kicad-scene-library-package/1',
    catalog_id: options.catalogId || sha(Buffer.from('test-catalog')),
    source_version: 'test-fixture',
    compiler_version: '0.1.0',
    source_schema: 'kicad-scene-library/1',
    source_revision: 'test',
    counts: {symbols: 2, footprints: 1, symbol_libraries: 1, footprint_libraries: 1},
    compression,
    search: descriptor('search.json.br', searchPacked, searchRaw),
    provenance: descriptor('provenance.json.br', provenancePacked, provenanceRaw),
    indexes,
    libraries,
  };
  manifest.package_id = sha(Buffer.from(canonical(manifest)));
  files.set('manifest.json', Buffer.from(JSON.stringify(manifest), 'utf8'));
  const source = {
    calls: new Map(),
    bytes(path) {
      if (!files.has(path)) throw new Error('missing fixture file ' + path);
      const value = files.get(path);
      this.calls.set(path, (this.calls.get(path) || 0) + 1);
      return Uint8Array.from(value);
    },
  };
  return {manifest, files, source};
}

function openFixture(options = {}) {
  const fixturePackage = buildPackage(options);
  return openCompressedCatalog(fixturePackage.source, {
    decompress: bytes => new Uint8Array(zlib.brotliDecompressSync(bytes)),
    ...options,
  }).then(catalog => ({...fixturePackage, catalog}));
}

test('compressed reader opens, verifies and lazily resolves a symbol chain', async () => {
  const {catalog, source} = await openFixture();
  assert.equal(catalog.manifest.schema, 'kicad-scene-library-package/1');
  assert.equal(source.calls.get('symbols/Test.json.br'), undefined, 'opening must not fetch symbol payloads');
  const gate = await catalog.symbol('Test:Gate');
  assert.equal(source.calls.get('symbols/Test.json.br'), 1, 'one shard fetch must serve both symbols');
  assert.equal(gate.object.id, 'Test:Gate');
  assert.match(gate.definition, /^\(symbol "Test:Gate"/);
  assert.match(gate.definition, /\(property "Reference" "U"/);
  assert.match(gate.definition, /\(symbol "Gate_1_1"/);
  const alias = await catalog.symbol('Test:Alias');
  assert.match(alias.definition, /^\(symbol "Test:Alias"/);
  assert.match(alias.definition, /\(property "Value" "Alias"/);
  assert.ok(alias.definition.includes('(symbol "Alias_1_1"'), 'inherited unit names must be rebased');
  assert.deepEqual(alias.chain.map(entry => entry.id), ['Test:Gate', 'Test:Alias']);
  assert.equal((await catalog.object('symbol', 'Test:Gate')).id, 'Test:Gate');
  assert.equal((await catalog.object('footprint', 'Test:Demo')).id, 'Test:Demo');
  assert.equal((await catalog.footprint('Test:Demo')).id, 'Test:Demo');
  const pair = await catalog.pair('Test:Gate', 'Test:Demo');
  assert.deepEqual(pair.parity, {missing: ['4'], extra: []});
});

test('compressed reader emits a stable search index and package counts', async () => {
  const {catalog} = await openFixture();
  const search = createSearch(await catalog.searchIndex());
  assert.equal(search.rows, 3);
  assert.deepEqual(search.search('Test:Gate').map(row => [row.id, row.kind]), [['Test:Gate', 'symbol']]);
  const gateSearch = search.search('gate', {kind: 'symbol'});
  assert.equal(gateSearch[0].id, 'Test:Gate');
  assert.ok(gateSearch.every(row => row.kind === 'symbol'));
  assert.deepEqual(search.search('', {kind: 'footprint'}).map(row => row.id), ['Test:Demo']);
  assert.deepEqual(search.search('', {library: 'Test', minPins: 4}).map(row => row.id), ['Test:Alias', 'Test:Gate']);
  assert.deepEqual(search.search('', {footprint: 'DIP'}), []);
  const firstPage = search.page('', {limit: 2});
  assert.equal(firstPage.total, 3);
  assert.equal(firstPage.results.length, 2);
  const secondPage = search.page('', {limit: 2, offset: 2});
  assert.equal(secondPage.total, 3);
  assert.deepEqual(secondPage.results.map(row => row.id), ['Test:Gate']);
  assert.equal((await catalog.libraries('symbols'))[0].object_count, 2);
});

test('compressed reader rejects integrity, identity, schema and path violations', async () => {
  const packageFixture = buildPackage();
  const open = source => openCompressedCatalog(source, {decompress: bytes => new Uint8Array(zlib.brotliDecompressSync(bytes))});

  const corruptManifest = JSON.parse(JSON.stringify(packageFixture.manifest));
  corruptManifest.catalog_id = '0'.repeat(64);
  const manifestSource = {...packageFixture.source, bytes: path => path === 'manifest.json' ? Buffer.from(JSON.stringify(corruptManifest)) : packageFixture.source.bytes(path)};
  await assert.rejects(open(manifestSource), CatalogError);

  const tampered = new Map(packageFixture.files);
  const payload = tampered.get('symbols/Test.json.br');
  payload[0] ^= 0xff;
  const tamperedSource = {...packageFixture.source, bytes: path => tampered.get(path) ?? packageFixture.source.bytes(path)};
  const tamperedCatalog = await open(tamperedSource);
  await assert.rejects(tamperedCatalog.object('symbols', 'Test:Gate'), /compressed hash mismatch/);

  const wrongIdentity = await openFixture();
  await assert.rejects(wrongIdentity.catalog.object('symbols', 'Missing:Gate'), /not found/);
  await assert.rejects(wrongIdentity.catalog.object('symbols', 'badid'), /invalid canonical/);

  const bounded = await openFixture({maxObjectBytes: 10});
  await assert.rejects(bounded.catalog.object('symbols', 'Test:Gate'), /size limit/);

  assert.throws(() => createHttpSource('https://example.test/catalog/').url('../manifest.json'), /unsafe/);
  assert.throws(() => new CompressedCatalog({schema: 'unknown'}, packageFixture.source), /schema/);
});

test('compressed reader deduplicates in-flight reads and bounds the library cache', async () => {
  const {catalog, source} = await openFixture({libraryCacheSize: 1});
  await Promise.all(Array.from({length: 8}, () => catalog.object('symbols', 'Test:Gate')));
  assert.equal(source.calls.get('symbols/Test.json.br'), 1);
  await catalog.object('footprints', 'Test:Demo');
  await catalog.object('symbols', 'Test:Gate');
  assert.equal(source.calls.get('symbols/Test.json.br'), 2, 'single-entry cache must evict the symbol library');
  assert.equal(source.calls.get('footprints/Test.json.br'), 1);
});

test('compressed reader rejects unsafe descriptors before fetching them', async () => {
  const {manifest, source} = buildPackage();
  const copy = JSON.parse(JSON.stringify(manifest));
  copy.indexes.symbols.path = '../escape.json.br';
  copy.package_id = sha(Buffer.from(canonical(Object.fromEntries(Object.entries(copy).filter(([key]) => key !== 'package_id')))));
  const unsafeSource = {...source, bytes: path => path === 'manifest.json' ? Buffer.from(JSON.stringify(copy)) : source.bytes(path)};
  const catalog = await openCompressedCatalog(unsafeSource, {decompress: bytes => new Uint8Array(zlib.brotliDecompressSync(bytes))});
  await assert.rejects(catalog.libraries('symbols'), /unsafe catalog path|invalid descriptor path/);
});

const realPackage = process.env.KICAD_SCENE_TEST_PACKAGE;
test('full compressed package retrieves every source object', {skip: !realPackage}, async () => {
  const catalog = await openCompressedCatalog(
    {bytes: path => fs.readFile(`${realPackage}/${path}`)},
    {decompress: bytes => new Uint8Array(zlib.brotliDecompressSync(bytes, {maxOutputLength: 64 * 1024 * 1024}))},
  );
  const search = await catalog.searchIndex();
  assert.equal(catalog.manifest.counts.symbols + catalog.manifest.counts.footprints, 38379);
  assert.equal(search.records.length, 38379);
  assert.equal((await catalog.libraries('symbols')).length, 223);
  assert.equal((await catalog.libraries('footprints')).length, 155);
  const fields = new Map(search.fields.map((field, index) => [field, index]));
  const byLocator = new Map();
  for (const row of search.records) {
    const record = {id: row[fields.get('id')], kind: row[fields.get('kind')], locator: row[fields.get('locator')]};
    if (!byLocator.has(record.locator)) byLocator.set(record.locator, []);
    byLocator.get(record.locator).push(record);
  }
  let count = 0;
  for (const records of byLocator.values()) {
    for (const record of records) {
      const object = await catalog.object(record.kind, record.id);
      assert.equal(object.id, record.id);
      assert.equal(object.kind, record.kind);
      count++;
    }
  }
  assert.equal(count, 38379);
});

test('native symbol properties accept whitespace and unquoted atoms', async () => {
 const original = objects.Gate;
 try {
  const native = original.native.text.replace(/\(property\s+"Reference"/, '( property Reference').replace(/\(symbol\s+"Gate_/, '( symbol "Gate_');
  assert.notEqual(native, original.native.text);
  objects.Gate={...original,native:{...original.native,text:native,sha256:sha(Buffer.from(native))}};
  const {source}=buildPackage();
  const catalog=await CompressedCatalog.open(source,{decompress:zlib.brotliDecompressSync,sha256:sha});
  assert.match((await catalog.symbol(original.id)).definition,/property\s+Reference/);
 } finally {objects.Gate=original;}
});
