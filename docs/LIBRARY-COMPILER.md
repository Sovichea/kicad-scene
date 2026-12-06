# Static library compiler: local validation

No KiCad executable, GUI, network access or third-party Python packages are required. Use Python 3.10–3.13 (the existing project range). The compiler reads the installed native libraries, never changes them, and writes a new output directory. Both KiCad 6–9 packed `.kicad_sym` libraries and KiCad 10 `.kicad_symdir` libraries are discovered directly beneath the symbol root. Footprints are read from `.pretty` directories beneath the footprint root. The original native formats are preserved; legacy `.lib` files are not supported. Directory libraries without the conventional suffix and arbitrary nested/custom layouts are not automatically discovered.

## Windows quick test

From your existing clone:

```powershell
git fetch origin
git switch develop/agent-native
python -m pip install -e .
$kicad = 'C:\Program Files\KiCad\10.0\share\kicad'
kicad-scene library build --symbols "$kicad\symbols" --footprints "$kicad\footprints" --output outputs\library-smoke --source-version 10.0 --symbol-library Device --footprint-library Resistor_SMD
kicad-scene library verify outputs\library-smoke
```

Adjust `$kicad` to the actual installed path. The smoke build is intentionally filtered and is not the full catalog. Source-version is a user-supplied provenance label, not automatic detection; file hashes record the exact source bytes independently.

Full catalog, once the smoke build succeeds:

```powershell
Measure-Command { kicad-scene library build --symbols "$kicad\symbols" --footprints "$kicad\footprints" --output outputs\library-full --source-version 10.0 }
kicad-scene library verify outputs\library-full
Get-Content outputs\library-full\build-report.json
```

Use a new output directory for every build; the compiler refuses overwrite. `python -m kicad_scene.library library build ...` is also available. On Linux/macOS pass the corresponding explicit paths. The command prints a progress line per library and writes the final build report. Exit code 0 means complete/verified, 2 means failure. An incomplete build retains diagnostics and partial files, **without a manifest**. Do not serve or publish that directory. Share `build-report.json`, elapsed time, and any failing library names; private source content should not be shared unnecessarily. No need to upload the entire generated catalog.

## Output contract

```
outputs/library-full/
  build-report.json
  api/v1/
    manifest.json
    sources.json
    symbols/index.json
    symbols/<library-key>/index.json
    symbols/<library-key>/items/<object-key>.json
    footprints/index.json
    footprints/<library-key>/index.json
    footprints/<library-key>/items/<object-key>.json
```

All descriptor `path` values, including `base_scene` and `footprint_scene`, are relative to the manifest directory (`api/v1/`). Use the recorded paths rather than constructing a URL from a component name. The original `Library:Name` identity is unchanged. Safe readable slugs plus a stable SHA-256 prefix prevent conflicts across Unicode, special characters and case-insensitive Windows paths. Do not rename generated files.

The manifest contains schema, compiler version, source label, scope, counts and SHA-256/size descriptors for both category indexes and source inventory. Its catalog ID hashes the canonical manifest without `catalog_id`; index hashes transitively pin object bytes. Each category index provides library labels (derived from names), counts and library-index descriptors. Each library index provides name, description, keywords, metadata, object path and integrity fields, not geometric primitives. Symbol index fields include unique pin-number count across units/styles, unit count, body styles, exact declared footprint, filters, and inheritance. Footprint index fields distinguish physical pad records from unique numbered copper pads; mounting values are native pad types. A declared footprint link is an association, not pin-pad parity or electrical compatibility; a filtered catalog may omit the target.

Individual object records use `kicad-scene-library-object/1`:

- `native.text`: exact original footprint file (including line endings/BOM if present), or exact top-level symbol expression from its containing file. A symbol also has raw native header expressions, source file path relative to the input root and source hash. Reconstructing an entire packed file byte-for-byte is not promised. Inherited symbols link to their base and retain their own original source. Unknown native syntax remains in the original text even if not projected.
- `geometry`: all symbol unit/body-style groups with numeric pin positions, electrical type, names/numbers, lengths, hidden state, alternate functions, property and graphic nodes; derived symbols resolve base geometry and inherited metadata. Footprints include pad positions, sizes, layers, drill descriptors, custom pad options/primitives, graphics, zones, fields and model references. Graphic nodes retain their native tagged arrays (numeric atoms are strings); symbol y is up, footprint y is down. 3D assets are not copied. This is a normalized authoring record, **not** the existing `kicad-scene/2` review snapshot, an exact rendering engine, or a native serializer. The existing preview engine currently omits some units/styles; it is not the preservation layer. Native syntax coverage, geometry projection completeness, inheritance corner cases and fidelity on the full installed library need validation.

The verifier checks descriptor hashes/sizes, identities, counts, source inventory, declared footprint links, base links and native text hashes. It does not run ERC/DRC, validate datasheets or prove native re-import. No catalog is valid without a manifest. The compiler refuses output inside the input roots and does not read 3D model files, project directories or external symlink targets.

Structural contract files live in [`schemas/library-v1`](../schemas/library-v1/README.md); runtime verification is dependency-free and does not require a JSON Schema package.

## Test status and publication gate

Twelve new constructed-fixture regression tests cover packed/unpacked files, all units and alternate styles, derived metadata, custom and slotted pads, native text, footprint links, repeatability, filters, malformed inheritance, duplicate libraries, safe paths, no-overwrite and tampering. Run `python -m pytest -q tests/test_library_compiler.py`.

The complete installed KiCad 10.0.8 corpus was measured on Windows 11 x64:

| item | value |
| --- | ---: |
| Symbol libraries / symbols | 223 / 22,911 |
| Footprint libraries / footprints | 155 / 15,468 |
| Derived symbols | 12,326 |
| Input bytes | 411,514,564 |
| V1 expanded bytes / files | 1,177,082,944 / 38,761 |
| Build time / peak RSS | 160.3 s / 195,702,784 bytes |
| Verify time | 24.7 s |
| Build or integrity failures | 0 |
| V1 gzip / Brotli stream | 77,016,299 / 27,695,902 bytes |

The selected architecture is V1 with Brotli-compressed distribution. V2 geometry dedup saved only 9.2% uncompressed and did not improve Brotli size; V3 native-first reached 621,040,377 bytes and 17,984,294 bytes Brotli but requires new browser native geometry parsers and cold symbol retrieval of 154 to 549 ms. See [`experiments/library-catalog-evaluation/decision.md`](https://github.com/Sovichea/kicad-scene/blob/763074c41009474c68cbe4b74331b8c760f1caef/experiments/library-catalog-evaluation/decision.md). The catalog schema remains `kicad-scene-library/1`; no Task B schema change was made.

Official source references: [KiCad 10 schematic editor documentation](https://docs.kicad.org/10.0/en/eeschema/eeschema.html) (unpacked libraries and derived symbols), [symbol library format](https://dev-docs.kicad.org/en/file-formats/sexpr-symbol-lib/), [official symbols](https://gitlab.com/kicad/libraries/kicad-symbols) and [official footprints](https://gitlab.com/kicad/libraries/kicad-footprints). Before public redistribution, pin the upstream versions, audit the corpus for private/local components and comply with the upstream library license and attribution obligations. This compiler does not publish anything.

## Browser preview

The independent [library renderer](../packages/renderer/README.md) reads the existing object JSON and generates SVG on demand. No compiler flags, extra generated assets or schema changes are required. Its local preview page can open one compiled object; full installed-library visual coverage is pending. The separate catalog website will handle viewport-based fetching and caching.
