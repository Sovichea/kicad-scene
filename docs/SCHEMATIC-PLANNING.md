# Structured visual schematic planning

For legacy projects and unported operations, use `packages/authoring/schematic-plan.mjs` through the project-local kit. The
planner and native writer share the existing `Sheet` geometry and transforms.
The agent owns the approved parts, pin/net mapping, functional topology,
orientations and visual judgment. No native schematic is emitted while editing
or rendering a draft. The planning JSON is resolved geometry, not a second
netlist or an SVG reconstruction. Keep actual native review, ERC, independent
audit and exact compose reproduction as the M2 acceptance authority.

## Python migration first increment

The target architecture is **one Python engineering runtime and one authoritative
set of rules**. The new Python APIs are supported for a subset of the authoring
workflow, not a drop-in replacement for all existing JavaScript projects. Keep
legacy artifacts and their reproducibility until equivalent native validation
passes. No new independent JavaScript geometry/audit implementation is needed.

| Area | Python entry point | Coverage |
| --- | --- | --- |
| Catalog discovery and exact definitions | `kicad_scene.catalog.Catalog`, `ReferenceCatalog`; existing `catalog` CLI | Search, pinned manifests, hash-checked compressed shards, local/HTTPS cache, exact symbol inheritance and footprint/pin parity, reference artifacts. |
| Schematic planning | `kicad_scene.schematic_plan.SchematicPlan` | Single-sheet approved part placement, pin alignment, orthogonal wires, fields, simple labels/ports, NCs, block assembly, notes, deterministic snapshots, scoped connected moves, preflight and native-shaped serialization. |
| PCB authoring | `kicad_scene.board_plan.BoardPlan` | Exact native footprint projection, both board sides, cardinal rotation, pad lookup, tracks, through vias, unfilled regions, portable geometry and existing audit/export. |
| Shared verification | existing `sch`, `connectivity`, `schematic_audit`, `pcb_model`, `routing.geometry` | No second acceptance rule set. Native audit/plot/ERC/DRC and milestone gates unchanged. |

Example using actual catalog definitions and an approved single-sheet part map:

```python
from kicad_scene.catalog import Catalog
from kicad_scene.schematic_plan import SchematicPlan

catalog = Catalog()
resolved = catalog.symbol("Device:R")
parts = [
    {"ref": "R1", "lib_id": "Device:R", "value": "100R",
     "pins": {"1": None, "2": "JOIN"}},
    {"ref": "R2", "lib_id": "Device:R", "value": "100R",
     "pins": {"1": "JOIN", "2": None}},
]
# Toy example only; use actual approved M1 pins and no-connects in real designs.
plan = SchematicPlan(parts, {"Device:R": resolved["definition"]},
                     intent_revision="approved-m1", catalog_revision=catalog.manifest["package_id"])
plan.place("R1", (50.8, 50.8), angle=90)
plan.place_facing(("R1", "2"), ("R2", "1"))
plan.connect(("R1", "2"), ("R2", "1"))
plan.no_connect("R1", "1").no_connect("R2", "2")
for ref in ("R1", "R2"):
    if plan.auto_fields(ref):
        raise ValueError("Review unresolved fields")
plan.render_svg("draft.svg")
plan.save("draft.plan.json")
print(plan.inspect_geometry())
# Review the SVG and resolve any findings before writing a candidate.
# plan.export_native("candidate.kicad_sch")
```

Coordinates are mm; electrical points use the 1.27 mm grid and field/note
positions use quarter-grid. The snapshot schema is `kicad-scene-python-plan/1`;
it is distinct from the legacy JS schema. `from_snapshot` needs the original
approved inputs and checks every part/definition digest. `append_block` translates
an isolated block atomically. Connected moves require a clear complete local
plan and a single wire arm at each connected pin; unsupported moves fail closed.
`auto_fields` fills absent fields only and checks candidates with the same Python
geometry rules, including the existing horizontal resistor tolerance. It
tries centered sites first, then nearby offsets along the symbol edges.
Check the returned list of unresolved field names. On a stubborn case, call
`plan.auto_fields(ref, report=True)` for the tried-site count and the drafting
rules blocking those sites; then reflow local geometry or set the field
explicitly and rerun the audit. Do not shrink text to force a fit. The preview
uses the current scene renderer and is not a pixel-identical KiCad plot.

In the approved pin map, use `None` for unused pins. A normal unused pin
requires an explicit `plan.no_connect(ref, pin)`. A hidden catalog pin
whose electrical type is intrinsically `no_connect` stays unwired and
unmarked; hiding a normal pin does not waive the marker requirement.

PCB planning saves the existing `pcb-geometry/1` contract and triggers native
placement geometry parity on export. No new routing or DRC engine is introduced.
The physical audit reports draft copper connectivity and clearances; it does not
replace project-level rules or native DRC, manufacturing and electrical signoff.

### Python hierarchy and native correction replay

The Python `HierarchyPlan` accepts reviewed child `SchematicPlan` objects with
identical project, approved intent and catalog identities. The root layout is
explicit, in millimetres. Each child port has an explicit root net, edge and
vertical offset; local nets in different children are not joined merely by name.
For example, given reviewed `left` and `right` child plans with ports `FROM`
and `TO` and the same project name:

```python
from kicad_scene.hierarchy_plan import HierarchyPlan
from kicad_scene.native_corrections import (
    capture_native_corrections, read_native_files, write_replayed_files,
)

root = HierarchyPlan(left.project, intent_revision=left.intent_revision,
                     catalog_revision=left.catalog_revision)
root.add_sheet(left, at=(50.8, 50.8), size=(25.4, 25.4),
               ports={"FROM": {"net": "LINK", "side": "R", "offset": 12.7}})
root.add_sheet(right, at=(127, 50.8), size=(25.4, 25.4),
               ports={"TO": {"net": "LINK", "side": "L", "offset": 12.7}})
root.connect(("left", "FROM"), ("right", "TO"))
root.render_svg("outputs/root.svg")
root.save("source/root.plan.json")
# Inspect the root SVG and preflight, then export into a new directory.
root.export_native("outputs/candidate")
```

Track the approved parts/definitions, child snapshots, and root snapshot.
`HierarchyPlan.from_snapshot` verifies child digests before reconstructing the
same root. The supported layout is one root with distinct flat child files;
root boxes and their wires are reviewed, not automatically arranged. It uses
the existing native loader, geometry rules, pin connectivity resolver and
stable UUID generation. Native KiCad still independently checks the emitted
hierarchy. Repeated/nested sheet instances are not yet supported.

For geometry-only native refinements, regenerate `root.native_files()` from
those persistent compose inputs. Capture and replay against finalized native
files without replacing them:

```python
import json
baseline = root.native_files()
finalized = read_native_files("source/native")
record = capture_native_corrections(
    baseline, finalized, root=root.project + ".kicad_sch",
    project=root.project, intent_revision=root.intent_revision,
)
# Persist the correction record in tracked source inputs.
with open("source/native-corrections.json", "w", encoding="utf-8") as f:
    json.dump(record, f, ensure_ascii=False, indent=2)
write_replayed_files("outputs/reproduced", baseline, record,
                     intent_revision=root.intent_revision)
```

Replay binds every baseline and finalized sheet hash and the approved intent
revision; it verifies electrical pin partitions, component identities/values,
embedded definitions, port aliases and net classes. It preserves exact native
UTF-8 bytes and refuses changed inventory, stale inputs, floating islands or
incomplete electrical evidence. This is a deliberately conservative correction
scope, not an approval of functional changes or arbitrary imported projects.
Run `schematic-reproduction` with all persistent compose inputs, native plot
review, independent audit and ERC as before. Do not record a render or audit of
an earlier candidate as finalized evidence.

The headless CAD backend remains opt-in on the experiment branch. It executes
native edits in isolated candidates; the deterministic Python writer and replay
remain necessary for exact reproducibility because the upstream backend may
allocate new UUIDs on each execution.

**Still to port before removing Node:** nested and repeated hierarchy instances,
actual catalog power symbols and flags, net-class directives/rule areas,
diagonal crossover support, label-orientation/diagnostic overlays, broader
native edit and backend compilation coverage, legacy snapshot conversion and
full demo/fixture parity. Keep legacy project reproduction and its tests until
equivalent checks pass. Browser presentation code and external native routing
and simulation executables are outside the engineering language migration.

## Legacy JavaScript planning contract

## Plan and assemble

Supply the same options as `Sheet` plus `intentRevision` (the approved M1
revision) and `catalogRevision` (the actual pinned catalog identity). Supply
exact catalog objects and native definitions and the approved `parts` list.
Plan coordinates are integer 50 mil grid units; field/note anchors can be
quarter-grid. See the [public recipe](agent-context/AUTHORING.md#2-schematic-composition).

| Operation | Contract |
| --- | --- |
| `placeSymbol`, `pinGeometry`, `placeFacing`, `connectFacing`, `connectPins`, `connect` | Existing shared primitives with actual catalog geometry. |
| `alignPins(from,to,{direction,gap,angle,mirror,style})` | Place an unplaced target at a pin-relative offset. Tuples are `[ref,pin,unit?]`; direction left/right/up/down, explicit rotation; no inferred connection. |
| `placeRelative(ref,anchor,{offset,angle,unit,anchorUnit,mirror,style})` | Relative symbol origin. |
| `distribute(refs,{at,step,angle,unit})` | Explicit uniform bank, atomic on invalid input. |
| `autoFields`, `fitBlock`, `bounds` | Shared measured text/geometry placement, frame fitting and local content extents. |
| `renderSVG({complete:false,diagnostics:true})` | Draft SVG of actual catalog geometry, optionally overlay blocking geometry envelopes. `complete:true` requires structural validation. |
| `inspectGeometry()` | Measured envelopes, readability findings, clearance advisories, missing symbols/fields and local electrical validation state. No native qualification. |
| `snapshot()` / `SchematicPlan.fromSnapshot(options,record)` | Persist and restore exact resolved positions, field anchors, wire paths, labels, notes, frames, NCs, junctions and supported class directives. Reject stale part/catalog/intent identity. |
| `appendBlock(snapshot,{offset})` | Translate a disjoint block into the lead plan; reject stale part identity or duplicate symbols atomically. |
| `suggestLabelOrientations()` / `applyLabelOrientations(proposal)` | Preview and apply L/R flips only when they reduce findings without introducing others. Anchors and nets are preserved, stale previews rejected. |
| `move(ref,{dx,dy,angle,unit})` / `rotate(ref,angle,{unit})` | Scoped connected movement of a complete local circuit. Retains stationary endpoints, NCs and labels coincident with moved pins. Validate candidate and reject new geometry findings. |
| `toSheet()` | Explicit materialization; structural validation, no second placement or field layout. |

Save block/sheet plans in tracked `source/` and review SVGs in ignored
`outputs/`. Delegate disjoint blocks with exact part subsets, M1/catalog IDs,
frozen net/interface mappings and fixed reference allocation. Each worker
returns its snapshot, render and findings. The lead checks identity and places
blocks by their actual bounds; final geometry and connectivity must be reviewed
on the assembled sheet. A block may use local labels for its agreed interfaces;
do not replace directly connected internal circuits with labels. Plan a compact
local circuit before allocating a page region. Use `planHierarchy(options)`
from `hierarchy.mjs` to preview actual root sheet boxes, ports and routed
interconnect. Persist its `plan`; pass `reviewedRoot:plan` to `composeHierarchy`
with the same complete child sheets. A root geometry mismatch is rejected.

## Executable electrical intent

Define critical, explicit checks from M1 in `docs/electrical-assertions.json`.
Use the actual revision string passed to `workflow complete M1 --revision`.
For older approved designs, derive assertions from the approved documents
without changing requirements. When present at M1 the file is automatically
recorded as evidence. Changing that approved file requires reopening M1.

```json
{
  "schema": "kicad-scene-electrical-assertions/1",
  "intent_revision": "approved-m1-revision",
  "assertions": [
    {"id":"reset-pull", "type":"pull_to_net", "component":{"ref":"R1"}, "a":"RESET_N", "b":"+3V3", "resistance_ohm":10000},
    {"id":"supply-cap", "type":"decoupled_to_net", "component":{"ref":"C1"}, "a":"+3V3", "b":"GND", "capacitance_f":1e-7},
    {"id":"flash-clock", "type":"pin_on_net", "pin":{"ref":"U1","pin":"18"}, "net":"FLASH_SCLK"}
  ]
}
```

These are illustrative identifiers, not a project pin map. Run:

```sh
kicad-scene electrical-assertions source/board.kicad_pro --assertions docs/electrical-assertions.json --format json -o docs/electrical-assertion-report.json
```

Supported types: `pin_connected`, `pin_on_net`, `no_connect`, `same_node`,
`separate_nodes`, `component_between`, `pull_to_net`, `decoupled_to_net`.
Pin selectors use `ref`, `pin` and optional exact `sheet` (instance path)
and `unit`. Net selectors are exact names or `{name,sheet}` alias selectors.
Two-terminal checks require explicit component identity and the two intended
nodes (`a`, `b`); pull/decoupling checks recognize stock resistor/capacitor
families. Optional expected SI values use `resistance_ohm` or `capacitance_f`
and `relative_tolerance` (fraction, default exact). Custom passive families
can use `component_between` instead. The report includes resolved identity,
node evidence, input digests and pass/fail/unknown. Ambiguous, missing or
unsupported evidence is unknown, not a pass. Exit 0 = all pass, 1 = at least
one fail, 3 = unknown with no fail, 2 = invalid specification/input. Full
`schematic-audit` automatically checks the assertion file beside its references
record, includes its hash in freshness and blocks fail/unknown. Local diagnosis
skips electrical assertions. M2 independently reruns the full audit; it also
checks the specification identifies the approved M1 revision. Existing
projects without a specification remain supported. These checks establish
selected connectivity and nominal value constraints, not electrical behavior,
frequency response, decoupling effectiveness or physical copper continuity.

## Focused PCB evidence

```sh
kicad-scene pcb-diagnose source/board.kicad_pcb --net +3V3 --summary --format json
```

Returns bounded evidence from the existing canonical copper model: pad,
track, via and zone counts, occupied copper layers, bounds, smallest track
width, stored fill area by layer, actual physical components, terminal groups
and short findings. `--limit` controls detail size, not analysis coverage.
Missing/duplicate identities or missing fill can make evidence incomplete;
no qualification claim is made. Use independent current fill and strict DRC
for acceptance. Track width is not minimum copper neck or current capacity.

## Scope and stopping criteria

This increment reuses conservative geometry envelopes and measured KiCad
font extents. SVG glyphs and some port/power graphics are approximate; native
KiCad plots are authoritative. Connected motion supports a complete supported
local circuit and one wire arm per moved pin, not arbitrary branch/junction
relocation, repeated hierarchy, net-class area edits or an automatic schematic
router. Unsupported moves fail without changing the plan. Native imported-file
edits still use the existing explicit UUID transaction and correction replay.
Root planning supports the existing one-level distinct-child hierarchy.

Regression tests cover catalog transforms, geometry persistence, stale
identities, atomic assembly/movement, label anchors, root preview, independent
native-format pin partitions, assertions and physical PCB summaries. Compare
full M2 agent runs from the same approved M1 before claiming time/token savings
or improved drafting quality. Stop when representative workflows converge to a
readable first native candidate with electrical parity; avoid solver expansion.

Design inspiration (reviewed source, not vendored code):
[KiCAD MCP wire dragging](https://github.com/mixelpixx/KiCAD-MCP-Server/blob/efb5ad6bfc19a165d156dc3615525d3f474d4acd/python/commands/wire_dragger.py),
[fixed-anchor label decluttering](https://github.com/mixelpixx/KiCAD-MCP-Server/blob/efb5ad6bfc19a165d156dc3615525d3f474d4acd/python/commands/schematic_declutter.py),
[net copper summaries](https://github.com/mixelpixx/KiCAD-MCP-Server/blob/efb5ad6bfc19a165d156dc3615525d3f474d4acd/python/commands/net_copper.py),
[EasyEDA MCP circuit assertions](https://github.com/vlab-software/easyeda_mcp/blob/bf8a1e7303933dde83819645aa87090431e763ee/src/schematic/checks.ts).

### Native power and net-class authoring

The deterministic Python writer accepts exact approved `#PWR`/`#FLG` parts with catalog definitions, no footprint and explicit single-pin net intent. `place_power(ref, at, angle=...)` validates power input alias/value or power-output flag type; these pseudo symbols are excluded from PCB/BOM and hide their reference field. Use `net_class(net, class_name, at, text_at=..., angle=90)` for an explicit native round directive. The independent resolver verifies actual net-class membership; the SVG previews its stem/field, while KiCad's native plot remains authoritative. The headless worker compiler still rejects unsupported directives and power symbols rather than approximating them; deterministic generation covers the newly supported subset.
