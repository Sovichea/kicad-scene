# Public authoring interface and command recipes

Read this before writing code. The engineering runtime is being consolidated
into Python. Prefer the installed Python public APIs for supported operations;
`catalog` CLI commands no longer invoke Node. Do not implement parallel
geometry/audit logic in project scripts. See the [Python migration contract](docs/SCHEMATIC-PLANNING.md#python-migration-first-increment)
for the exact supported subset. Legacy project-local JavaScript under
`.kicad-scene/packages/` is retained for existing projects and features not yet
ported (notably nested/repeated hierarchy instances, power symbols, net classes
and broader native edit coverage). Use explicit ESM imports only for that compatibility path.
Do not mix Python and JavaScript plan schemas or claim full migration.

## 1. Catalog and exact component definitions

For new designs, complete the reference-board research described in
[CATALOGS.md](CATALOGS.md) before selecting parts or proposing the design.
The installed `catalog library search`,
`symbol`, `footprint` and `pair` commands expose exact pinned catalog data.
Use the reference catalog for early architecture/form-factor research and later
placement and critical routing evidence, not as an automatic placement generator. No need to scan raw KiCad library files.

### Python catalog and planning entry points

```python
from kicad_scene.catalog import Catalog, ReferenceCatalog
from kicad_scene.schematic_plan import SchematicPlan
from kicad_scene.board_plan import BoardPlan

catalog = Catalog()  # honors offline source environment and verifies pinned identities
resistor = catalog.symbol("Device:R")
footprint = catalog.footprint("Resistor_SMD:R_0603_1608Metric")
print(catalog.pair("Device:R", footprint["id"])["parity"])
```

`SchematicPlan` accepts approved `parts` records (`ref`, `unit`, `lib_id`,
`value`, `footprint`, physical `pins` mapping), resolved native `definitions`,
and pinned `intent_revision` and `catalog_revision`. Positions and offsets are
**millimetres**, on the 1.27 mm electrical grid, with native symbol angles.
Use `place`, `place_facing`, `align_pins`, `place_relative`, `connect`, `wire`,
`field`, `auto_fields`, `no_connect`, `label`, `block`, `note`, `move`,
`snapshot`, `append_block`, `inspect_geometry`, `render_svg` and
`export_native`. Draft checks use the existing Python native loader, auditor
and connectivity resolver on in-memory native-shaped data. A clear planning
report does not establish M2 qualification. See the migration contract for a
complete small single-sheet example and current limitations.

`BoardPlan` accepts a pinned catalog and package identity, board outline, copper
layers, nets, rules and optional resolved constraints. `place` uses exact
catalog native footprint text; `pad`, `track`, `via`, `region`, `snapshot`,
`inspect_geometry`, `render_svg` and `save` use the existing PCB geometry
contract. Route/audit/export through the Python CLI; region outlines are not
proof of filled copper.

For reviewed single-root hierarchies use `kicad_scene.hierarchy_plan.HierarchyPlan`:
`add_sheet` with explicit port-to-net mappings, `connect` or `wire`, `render_svg`,
`save`, `inspect_geometry` and `export_native`. Persist the root and child
snapshots with their approved identities. `kicad_scene.native_corrections`
provides hash-bound exact replay of reviewed geometry-only native edits. See
[Python hierarchy and correction replay](docs/SCHEMATIC-PLANNING.md#python-hierarchy-and-native-correction-replay).
Use legacy authoring only for existing projects or unsupported features.

### Legacy JavaScript compatibility recipes

```js
// source/inspect-parts.mjs
import {openLibraryCatalog, searchLibrary} from '../.kicad-scene/packages/authoring/catalog-access.mjs';
const catalog = await openLibraryCatalog(); // default pinned public catalog; honors offline source environment
console.log((await searchLibrary(catalog, '0603', {kind:'footprint',limit:5})).results);
const resistor = await catalog.symbol('Device:R'); // {object, definition, chain}
const footprint = await catalog.footprint('Resistor_SMD:R_0603_1608Metric');
const pair = await catalog.pair(resistor.object.id, footprint.id);
console.log(JSON.stringify({symbol:resistor.object.id,footprint:footprint.id,parity:pair.parity},null,2));
```

Run `node source/inspect-parts.mjs`. Use `openLibraryCatalog({source: '/path/to/catalog'})`
for a trusted offline package; metadata search needs the compressed package.
The returned authoring objects are identical to the existing catalog API.
See [catalog API](packages/authoring/README.md) and [catalog compilation](docs/LIBRARY-COMPILER.md)
for advanced usage. Confirm actual MPN, datasheet pin functions, package and
pad dimensions before committing parts. Pair checks only compare pin/pad IDs.

## 2. Schematic composition

For the Python single-sheet and flat hierarchy APIs see the entry points
above. The following recipe describes the legacy JavaScript path, retained
for existing compose sources and features not yet available in Python.

**Plan in SVG first, materialize native geometry second.** Use the public
`SchematicPlan` API (`packages/authoring/schematic-plan.mjs`) with the approved
M1 part/pin/net mapping and pinned catalog definitions. It shares the `Sheet`
geometry model; do not write a separate SVG drawing script or manually
translate reviewed coordinates. Compose and visually inspect compact local
circuits first with `renderSVG()` and `inspectGeometry()`. Prefer relative
pin alignment, facing placement, deliberate wire paths and measured fields;
use diagnostic overlays to refine, not to chase microscopic imperfections.
Save each resolved `snapshot()` in tracked compose inputs under `source/`;
keep draft SVGs in `outputs/`. Subagents return independent block snapshots
with frozen interfaces and identical M1/catalog revision identities; the lead
assembles them with `appendBlock`, then reviews the entire sheet. Use
`planHierarchy` for root layout and port ordering before native serialization.
Materialize the reviewed plan with `toSheet()` and pass the reviewed root
geometry to `composeHierarchy`. Do not rerun field placement over reviewed
geometry. The SVG is a review artifact, not an electrical source. See the
public AUTHORING.md and schematic planning guide for the API and limits.
Small targeted corrections to existing schematics need not recreate a complete plan. Reserve full native
plotting, audit and ERC for the completed candidate, not each planning edit. Once the sheet
composition is satisfactory, serialize the native candidate and render every
root/child sheet using actual KiCad 10 plotting. Inspect all native plots at
page and block scale. From this point, correct residual drawing defects directly
in the authoritative native KiCad sheets (GUI or targeted native edit), NOT by
returning to SVG composition or regenerating over human edits. Replot and
inspect after each adjustment. Reconcile finalized native changes into the
original reproducible compose workflow using explicit source updates or
`captureNativeCorrections` / `replayNativeCorrections`. Regenerate into a
separate directory and require exact native sheet reproduction, not visual
similarity. Run `schematic-render`, complete per-sheet review observations,
and run `schematic-reproduction` with persistent compose inputs. Then run
independent native audit, lint, strict ERC and connectivity/parity checks.
M2 requires current native plot/review and reproduction evidence; no authoring
SVG fallback or stale composition report can substitute. If actual native
plotting or reproduction is unavailable, report the blocker, not approval.

### Structured SVG planning recipe

Use the installed `SchematicPlan`, not a separate geometry script. This small
example uses stock catalog resistors and an illustrative approved pin map.
See [schematic planning](docs/SCHEMATIC-PLANNING.md) for the API, block exchange,
assertions and limitations. Use the actual approved project mapping instead.

```js
import {mkdir, writeFile} from 'node:fs/promises';
import {openLibraryCatalog} from '../.kicad-scene/packages/authoring/catalog-access.mjs';
import {SchematicPlan} from '../.kicad-scene/packages/authoring/schematic-plan.mjs';
import {uuidFactory} from '../.kicad-scene/packages/authoring/schematic.mjs';
const catalog = await openLibraryCatalog();
const r = await catalog.symbol('Device:R');
const uuid = uuidFactory(), rootId = uuid();
const options = {id:'filter', title:'Series resistors', project:'filter', rootId,
  fileId:rootId, uuid, powerReference:()=>uuid(),
  intentRevision:'exact-approved-M1-revision', catalogRevision:'exact-pinned-catalog-id',
  parts:[{ref:'R1',k:'r',unit:1,value:'100R',footprint:'',pins:{1:'IN',2:'MID'}},
         {ref:'R2',k:'r',unit:1,value:'100R',footprint:'',pins:{1:'MID',2:'OUT'}}],
  objects:{r:r.object}, definitions:{[r.object.id]:r.definition}};
const plan = new SchematicPlan(options);
plan.placeSymbol('R1',30,30,90);
plan.placeFacing(['R1',2],['R2',1],{gap:2});
plan.connectFacing(['R1',2],['R2',1]);
plan.pinLabel('R1',1).pinLabel('R2',2);
plan.autoFields();
await mkdir('outputs/plans',{recursive:true});
await writeFile('outputs/plans/filter.svg',plan.renderSVG({diagnostics:true}));
console.log(plan.inspectGeometry());
// After inspecting and refining the SVG, persist the resolved geometry.
await writeFile('source/filter-plan.json',JSON.stringify(plan.snapshot(),null,2));
// In the compose script, restore from the reviewed JSON and same pinned inputs:
// const sheet = SchematicPlan.fromSnapshot(options, reviewed).toSheet();
// const native = sheet.native();
```

`planHierarchy(options)` returns the root SVG and resolved root plan without
native writes. Use `composeHierarchy({...options,reviewedRoot:reviewedPlan})`
for the actual hierarchy. Exact root geometry is checked before serialization.

Use the [manufacturer-led schematic composition guide](docs/SCHEMATIC-REFERENCES.md)
first: inspect exact manufacturer pin grouping, application schematic and layout,
follow the functional drawing arrangement, and record sources/deviations. Use
`schematic-reference` for actual local native reference geometry. Check audit freshness and use `schematic-diagnose` for targeted correction before reading framework internals; see [native diagnostics](../SCHEMATIC-DIAGNOSTICS.md). Before M2
approval independently run `schematic-audit` on the native root; label-only
local networks are not acceptable. Do not use geometry helpers to invent a
new arrangement when a suitable manufacturer reference exists.

```js
import * as api from '../.kicad-scene/packages/authoring/schematic.mjs';
import {verifyNative} from '../.kicad-scene/packages/authoring/verify.mjs';
import {renderLibraryObject} from '../.kicad-scene/packages/renderer/dist/index.js';
```

Use the [complete sensor composition](demo/sensor-filter/source/compose.mjs)
for a runnable construction with real catalog definitions. Supply the following
structures to the public API:

- `parts`: array of `{ref, k, unit, value, footprint, pins}`. `k` indexes
  `objects`; `unit` is the physical symbol unit number (1 for single-unit).
  `pins` maps string pin numbers to net names, or `null` for intentional NC.
- `objects`: map from `k` to the exact catalog `symbol.object`.
- `definitions`: map from catalog symbol ID to native `symbol.definition`.
- `uuid = api.uuidFactory()`; `rootId = uuid()`; construct `new api.Sheet({id,
  title, parts, objects, definitions, rootId, fileId: rootId, project, uuid,
  powerReference: () => nextUniquePowerReference()})`. For child sheets use
  the hierarchy example in the Uno demo. `project` is the native stem.
- Schematic positions and wire coordinates are integer 50 mil grid units,
  not mm. Fields/notes may use quarter-grid positions. Angles are cardinal.

| Operation | Contract |
| --- | --- |
| `sheet.placeSymbol(ref,x,y,angle=0,unit=1,{mirror,style})` | place exact symbol; optional reflection `x`/`y` |
| `sheet.pin(ref,number,unit=1)` | actual transformed `[x,y]` endpoint |
| `sheet.pinGeometry(ref,number,unit=1)` | copy of endpoint, outward unit vector, net, visibility and pin length |
| `sheet.placeFacing([ref,pin,unit?],[newRef,pin,unit?],{gap:2})` | place an unplaced symbol facing an existing pin; checks matching net, cardinal pose and occupied geometry |
| `sheet.connectFacing(from,to)` | connect aligned, oppositely directed pins of the same net |
| `sheet.connect(net,...points)` | explicit orthogonal polyline; 45-degree geometry only for short unjoined TX/RX crossovers |
| `sheet.connectPins([ref,pin,unit?],[ref,pin,unit?])` | straight aligned same-net endpoints |
| `sheet.label(net,point,side='R',kind='local')` | `local`, `port`, `global`; ports must be declared |
| `sheet.powerSymbol(net,point)` / `sheet.powerFlag(net,point)` | stock GND/+5V/+3V3 or power output marker |
| `sheet.noConnect(ref,pin,unit=1)` | mark declared null pin |
| `sheet.junction(net,point)` | explicit branch junction |
| `sheet.placeField(ref,'Reference' or 'Value',point,anchor,unit)` | fine-grid text placement |
| `sheet.block(title,x1,y1,x2,y2)` / `sheet.note(text,point,{block})` | named region and editable engineering notes |
| `sheet.autoFields({refs?,overwrite:false,maxOffset:8})` | place missing Reference/Value pairs near actual body geometry; return `placed`, `preserved`, `unresolved` |
| `sheet.fitBlock(title,{padding:2})` | resize existing frame around contained geometry and assigned notes; reject crossing geometry |
| `sheet.readabilityReport()` | structured pin escape, body/wire, text and block collision findings, even before connectivity is complete |
| `sheet.finalizeComposition({fitBlocks:[],fields:{}})` | fill missing field pairs, fit listed blocks, validate and report readability |
| `sheet.validate()` / `sheet.compositionReport()` | structural and wire-span/note-coverage evidence |
| `sheet.native()` / `sheet.svg(renderLibraryObject,{crop:"content"})` | KiCad text and SVG |

For a local series connection, place the anchor first and use the helpers:

```js
sheet.placeSymbol('U1', 40, 40);
sheet.placeFacing(['U1',5], ['R1',1], {gap:2}); // 2 grid units = 2.54 mm
sheet.connectFacing(['U1',5], ['R1',1]);
// Complete wires, labels and notes before placing fields.
const fieldResult = sheet.autoFields();
if (fieldResult.unresolved.length) throw Error(JSON.stringify(fieldResult.unresolved));
// After adding a named frame and notes, fit it without changing circuitry.
sheet.fitBlock('Signal input');
const review = sheet.readabilityReport();
console.log(JSON.stringify(review, null, 2));
```

These are local helpers, not a topology solver. `placeFacing` requires a
placed visible anchor, an unplaced target, the same intended net and distinct
endpoints. It tries the supplied cardinal angles (default all four); mirror
is explicit. Use actual `pinGeometry().outward` for branches and exits.
`autoFields` preserves explicit fields unless `overwrite:true`; resolve all
unplaced pairs and review any remaining findings. It uses the measured KiCad
stroke font, physical graphics envelopes and the currently authored wires.
`fitBlock` selects the content inside the existing frame; it rejects crossing
geometry and never moves symbols, notes or wires. A clear estimated report
is not native lint or visual acceptance. Use content-cropped SVGs for
readable review; the native page and coordinates remain unchanged.

Compose blocks from actual pin endpoints, not invented coordinates. Keep direct
wires local, add notes and inspect every SVG. Serialize a `files` object mapping
relative names to file contents. `Object.assign(files, api.projectFiles(files,
stem))` produces associated native project/library files. Call
`verifyNative(files, stem+'.kicad_sch', intended, expectedNC)` with `intended`
map `{NET: ['R1.1','J1.2', ...]}` and `expectedNC` array of `REF.PIN` strings
as in the sensor example. Write the files to disk, preserving relative paths.

```sh
kicad-scene erc source/board.kicad_sch --strict
kicad-scene lint source/board.kicad_sch --strict
kicad-scene netlist source/board.kicad_sch --strict -o outputs/netlist.json
```

See [full schematic API](packages/authoring/README.md) and
[readability](skills/kicad-schematic/references/schematic/readability.md).

### Multi-sheet design is the normal path for multi-function boards

At M1, decide the functional partition and interface names: e.g. root system
architecture, power, controller, communications and connectors. Each distinct
child file gets its own `Sheet` with exact parts and declared `ports`, a common
`rootId` and `project`, and a unique `sheetId` (root sheet symbol UUID) and
`fileId` (child schematic UUID). Compose recognizable circuits inside children;
use a single sheet only when the board genuinely has one small coherent
functional circuit. Do not concatenate unrelated blocks into one oversized sheet.
The root is an electrical system block diagram, not a list of sheets or a
collection of matching labels. Show inter-subsystem signal paths as actual
wires. Put inputs on the left and outputs on the right by default; retain
bidirectional interfaces and document feedback paths. Globally shared power
and ground may be omitted from the root only when they are actually global
within the child schematics. Keep distinct, switched or isolated rails explicit
where they explain the system. Never globalize signals just to hide wires.

```js
import {composeHierarchy} from '../.kicad-scene/packages/authoring/hierarchy.mjs';
// input and output are independently composed and checked Sheet instances.
// Each mapping covers every declared child port; identical parent net names
// connect across children by physical wires. Inputs default to L, outputs to R.
// GND is an actual global power symbol in both children, not a declared port.
const result = composeHierarchy({project, rootId, uuid,
  children: [
    {sheet: input, ports: {SIGNAL:{net:'SIG',direction:'output'}}},
    {sheet: output, ports: {IN:{net:'SIG',direction:'input'}}}
  ],
  intended: {SIG:['R1.2','J2.1'], GND:['J1.2','J2.2'], /* all other nets */},
  expectedNC: [] // populate all intentional no-connect pin IDs
});
// Write result.files under source/ or a build directory, keeping relative paths.
// Inspect result.report.sheets, rootLayout, rootInterconnect and singletonRootNets.
```

The helper finalizes missing fields and evaluates a bounded set of connectivity-aware root placements, including supplied order, connected chains and hub-centered order, with non-fixed port sides/rows as composition variables. It ranks successfully routed candidates by crossings, length, segment count and spread,
and connects each shared parent signal by orthogonal native wires with explicit
junctions at branches. It retains one naming label per connected net (not
matching labels as a replacement for wires). A singleton is drawn as a named
stub and reported for review. Specify port `direction` as `input`, `output`,
`bidirectional`, `tri_state` or `passive`; root sheet pins and child hierarchical
labels use the same native direction. `side: 'L' | 'R'` overrides the default
edge. Legacy string mappings are bidirectional, not inferred inputs/outputs.
For a finished root, prefer `at:[x,y]` in integer 50 mil grid units for **every** child to select intentional subsystem positions. Use optional `row:0,1,...` in port mappings to align facing rows (same-side row numbers must be unique); unassigned rows fill unused slots. Start with A4. Pass `overview:{at:[x,y],lines:['Short project description','Verified specification ...']}` to place the native project title and text at the chosen grid anchor. The measured overview region is reserved from sheet placement and routing; standard worksheet remains unchanged. Inspect `rootOrganization` wire length/crossings and the whole SVG; optimize the layout rather than enlarging paper to hide avoidable detours. The composer
checks page, title block, labels and reserved sheet extents. On routing failure
change root placement, port ordering/sides or paper; it never silently replaces
failed wires with matching labels. Shared global symbols or global labels are
reported in `rootInterconnect.globalNets`; do not declare those nets as root
ports simultaneously in this helper. The intended net partitions must still
include all their physical pins. Preserve real sources and ERC power drivers;
a missing driver is not excused by omitting a root power port.

The result includes all native child files, SVGs, project metadata and a
composition report. It independently verifies serialized net partitions.
Review every child and the root, including port names, directions, label scope,
and instance identities. It currently supports one level of distinct child
files only; repeated/nested native hierarchies are not generated by this API.
Use strict independent native-file ERC/netlist and lint over the root project.

Run the complete public example from the project root (with a configured catalog):

```sh
node .kicad-scene/examples/schematic-composition/multi-sheet.mjs outputs/hierarchy-example
kicad-scene erc outputs/hierarchy-example/multi-sheet.kicad_pro --strict
kicad-scene lint outputs/hierarchy-example/multi-sheet.kicad_pro --strict
```

The example demonstrates one root and three child sheets, wired directional
ports, implicit global GND, explicit port remapping, pin orientation, automatic
fields, fitted frames, rendered
review and independent native verification. Its topology is illustrative only.

## 3. PCB geometry and rendering

```js
import {Board, boardToScene} from '../.kicad-scene/packages/authoring/pcb.mjs';
import {renderScene} from '../.kicad-scene/packages/renderer/dist/index.js';
```

`new Board({title, outline:[xmin,ymin,xmax,ymax], layers, nets, rules,
catalogId, packageId, constraints, keepouts})` produces `board.model` with
schema `pcb-geometry/1`. Coordinates, widths and drills are millimetres.
`nets` is an array of distinct names; `layers` is ordered from `F.Cu` to `B.Cu`.
Use approved actual stackup and rule values, not demo defaults. Resolve
catalog IDs and manufacturing constraints as in the sensor demo's
[layout](demo/sensor-filter/source/layout.mjs) and
[fabrication](demo/sensor-filter/source/fabrication.mjs).

- `board.place(part, footprintObject, [x,y], angle=0, {fixed,referenceAt})`
  places a physical part `{ref,footprint,pins,value,...}`; `pins` must cover
  numbered copper pads. The footprint must be the exact verified catalog
  object. `fixed` does not grant mechanical approval.
- `board.pad(ref,pin)` returns the unique front-copper pad center; reject
  ambiguous/unsupported geometry rather than guessing.
- `board.track(net,layer,width,...points)`, `board.via(net,point,diameter,drill)`,
  `board.region(net,layer,outer,holes=[])` author explicit critical geometry.
  Use approved via sizes and width; vias are through-hole. Region rings are
  millimetre coordinates, not automatically filled islands.
- `boardToScene(board.model,board.objects,title)` returns scene data.
  `renderScene(scene,{layers:['F.Cu','F.Fab','F.SilkS','Edge.Cuts'],showFields:true})`
  returns `{svg,warnings,...}`. Save both, inspect placement and corridor capacity.
- Write `JSON.stringify(board.model,null,2)` to `outputs/board.json`. Keep the
  actual native definitions included by placement for native export. Do not use
  placeholder footprints to claim manufacturing acceptance.

```sh
kicad-scene parity source/board.kicad_sch --board outputs/board.json --strict
kicad-scene route outputs/board.json --audit --audit-review -o outputs/placement-audit.json
```

Use the [mechanical and routing-aware placement policies](skills/kicad-layout/SKILL.md)
through M3. For existing native boards, `kicad-scene route source/board.kicad_pro
--prepare -o outputs/board.json` creates a constraint-bound snapshot. Verify
actual geometry before authoring or routing.

## 4. Route and export

After human placement approval, author and verify critical copper and accept
internal M4. Use `pcb-route-board/1` for remaining ordinary routing. Example
intent shape (values are illustrative, not fabrication recommendations):

```json
{
  "schema": "pcb-route-board/1",
  "defaults": {
    "active_layers": ["F.Cu", "B.Cu"],
    "width_mm": 0.2,
    "via_diameter_mm": 0.5,
    "via_drill_mm": 0.25,
    "max_vias": 8,
    "max_length_mm": 200
  },
  "protected_nets": [],
  "protected_layers": [],
  "max_passes": 20
}
```

Populate the protected nets/layers, applicable per-net constraints and actual
manufacturing options before running. Preserve critical copper. See
[ROUTING.md](docs/ROUTING.md) for supported intent fields and limitations.
Use explicit consistent `--manufacturer`, `--profile`, `--stackup` and
`--dataset` flags where applicable across all stages. Commands below omit
these project-specific values; supply the approved values in real work.

```sh
kicad-scene route outputs/board.json --intent source/routing-intent.json -o outputs/routed.json --report outputs/route-report.json
kicad-scene fill outputs/routed.json -o outputs/filled.json --report outputs/fill-report.json
kicad-scene drc outputs/filled.json --strict --format json -o outputs/drc.json
kicad-scene export-native outputs/filled.json -o source/board.kicad_pcb --schematic source/board.kicad_sch --project source/board.kicad_pro
kicad-scene fill source/board.kicad_pcb -o source/board.kicad_pcb --force --report outputs/native-fill.json
kicad-scene parity source/board.kicad_pro --strict
kicad-scene drc source/board.kicad_pro --strict --require-current-zones --format json -o outputs/native-drc.json
# After preparing scene-project.json and simulation/pdn/intent.json:
kicad-scene generate delivery --force
```

Keep immutable copies before in-place native fill. Stop on nonzero exit, read
the diagnostic, correct the affected design and reverify. Do not silently use
`--no-verify`, `--allow-partial` or experimental bounded routing for acceptance.
Follow [delivery](skills/kicad-scene/references/delivery.md) for the final M6
review. Use the [PDN guide](docs/PDN.md) for physical source/load intent and
`pdn solve`/`pdn status`. The final delivery command requires PDN, actual native
3D and review HTML, not just a routed board. Keep the native export and local
libraries in `source/`, set the native stem in `scene-project.json` as shown in
the delivery guide, and present `build/project/board.review.html` with its
editable native project and verification evidence. Neither DRC nor DC PDN
proves hardware function.

### Simultaneous fanout architecture (M3/M4)

Before M3, prove every required dense-package pad escape simultaneously on actual footprint, copper, via, keepout and layer geometry. Temporary planning copper is allowed. Use direction-independent paths and direct/plane connections; a via alone is not proof. Implement local ordinary breakout before or alongside critical copper. Recheck the witness on actual fill after each M4 transaction and before M4 acceptance. Use the `fanout-audit` command and stage-specific report/plan/SVG in `docs/`; see [ROUTING.md](../ROUTING.md#mandatory-fanout-audit-m3-and-m4).

### Native PCB correction reproduction

Keep a deterministic native baseline and its effective project constraints. Capture scoped same-side footprint pose/reference-text and copper-net corrections, then reproduce exact native board bytes into a separate path:

```sh
kicad-scene pcb-corrections capture baseline.kicad_pcb reviewed.kicad_pcb --intent-revision REV --allow-part R1 --allow-net SIGNAL -o source/pcb-corrections.json
kicad-scene pcb-corrections replay baseline.kicad_pcb source/pcb-corrections.json --intent-revision REV -o outputs/reproduced.kicad_pcb
```

Add `--allow-reference-text` only for reviewed footprint legend edits. The capture and replay bind exact native bytes and the effective constraint fingerprint, reject unapproved footprint/copper changes, pad/footprint identity changes, side changes, board settings, keepouts and unknown geometry. Replay does not copy or change project settings. Preserve approved native project sidecars separately; verify the reproduced project with native DRC, parity, fanout, fill and PDN as applicable. This initial scope is not arbitrary native PCB migration.
