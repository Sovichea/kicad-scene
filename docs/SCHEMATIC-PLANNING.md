# Structured visual schematic planning

Use `packages/authoring/schematic-plan.mjs` through the project-local kit. The
planner and native writer share the existing `Sheet` geometry and transforms.
The agent owns the approved parts, pin/net mapping, functional topology,
orientations and visual judgment. No native schematic is emitted while editing
or rendering a draft. The planning JSON is resolved geometry, not a second
netlist or an SVG reconstruction. Keep actual native review, ERC, independent
audit and exact compose reproduction as the M2 acceptance authority.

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
