# Standalone PCB verification and DRC

`kicad-scene` verifies PCB geometry, physical copper connectivity and design
rules without running KiCad. KiCad is an optional differential oracle, not a
runtime requirement. The only added runtime dependency is `shapely>=2,<3` for
exact polygon validity, distance and union operations.

## Modules

| module | responsibility |
| --- | --- |
| `src/kicad_scene/pcb_model.py` | canonical millimetre geometry for `.kicad_pcb` and `pcb-geometry/1` |
| `src/kicad_scene/pcb_connectivity.py` | layer-aware physical copper graph, opens and shorts |
| `src/kicad_scene/parity.py` | schematic-to-PCB physical pin partition parity |
| `src/kicad_scene/project_config.py` | separate `kicad-scene.json` project settings |
| `src/kicad_scene/manufacturer.py` | manufacturer catalog, profiles, stackups and rule import |
| `src/kicad_scene/constraints.py` | effective constraint resolver with provenance |
| `src/kicad_scene/drc.py` | standalone DRC checks and stable findings |
| `src/kicad_scene/zone_fill.py` | deterministic in-memory rigid-PCB zone filling |
| `tools/validate_drc_defects.py` | deterministic threshold and defect injection |
| `tools/validate_drc_native.py` | native KiCad DRC differential and numeric defects |
| `tools/validate_zone_fill.py` | compare generated fills with stored native fills |
| `tools/validate_drc_corpus.py` | run a selected board corpus and aggregate coverage |

Coordinates are millimetres rounded to 1 nm. Arcs, circles, rounded pads and
stroked graphics are bounded polygon approximations and carry an explicit
geometry status. A finding is never promoted to exact when its geometry is
bounded.

## CLI

```powershell
# physical copper connectivity parity against the schematic
kicad-scene parity project.kicad_pro
kicad-scene parity project.kicad_pro --format json

# project rules from the .kicad_pro file beside the board
kicad-scene drc project.kicad_pro
kicad-scene drc board.kicad_pcb --strict

# a selected manufacturer profile
kicad-scene drc project.kicad_pro `
  --manufacturer jlcpcb `
  --profile fr4-4l-o1-i0.5-standard-color-routed

# full local JLCPCB archive import, including a physical stackup
kicad-scene drc project.kicad_pro --dataset C:\path\to\jlcpcb-kicad `
  --profile fr4-4l-o1-i0.5-standard-color-routed `
  --stackup JLC04161H-7628

# list or normalize a manufacturer catalog
kicad-scene manufacturer
kicad-scene manufacturer --dataset C:\path\to\jlcpcb-kicad --format json -o catalog.json

# include DRC in the existing verification command
kicad-scene verify project.kicad_pro --drc
kicad-scene verify project.kicad_pro --drc --manufacturer jlcpcb

# fill zone outlines in memory before DRC
kicad-scene drc project.kicad_pro --refill-zones
kicad-scene verify project.kicad_pro --drc --refill-zones
```

Exit codes follow the existing contracts:

| code | meaning |
| ---: | --- |
| 0 | clean supported analysis |
| 1 | one or more supported findings |
| 2 | execution or configuration error |
| 3 | incomplete analysis in strict mode |

`drc` and `parity` always report `incomplete` when a supported check lacks a
constraint, a construct is not modelled, or a stored zone fill is absent.
Strict mode returns 3 for that state. A selected profile rule that is not
evaluated also makes the result incomplete.

## Canonical PCB model

The model loads native `.kicad_pcb` files and the internal `pcb-geometry/1`
contract. It retains:

- copper layers, pads, tracks, arc tracks, vias, zones and explicit regions
- stored zone fill polygons with their declared layer
- keepouts, holes, slots, net ties and plated through-hole connectivity
- board outline loops, cutouts and open-outline status
- silkscreen lines and approximate text boxes
- board setup values such as `pad_to_mask_clearance`

Physical connectivity unions copper only when the shapes touch on a shared
layer. Plated pads and vias bridge their declared layer range. Net-tie groups
are explicit bridges. Opens and shorts are derived from the resulting physical
components, not from the assigned net names.

Parity compares normalized physical pin partitions, so net-name prefixes and
library-name differences do not create false errors. Project-specific pin
mappings, such as connector shell pads merged to one schematic pin, live in
`kicad-scene.json`, never in the engine.

## Constraint resolution

The resolver combines:

- board setup minimums from `.kicad_pro`
- netclass clearance and net-specific clearance
- custom `.kicad_dru` rules that use the supported condition subset
- selected manufacturer profile floors and conditional rules
- explicit CLI thresholds
- rules carried inside `pcb-geometry/1`

For minimum constraints the strictest applicable value wins. Manufacturer
floors therefore cannot be weakened by a project or CLI value. Every effective
value and every finding carries the source, rule name, layer, condition,
dataset version and the full candidate provenance.

Netclass track width, via diameter and via drill are routing defaults in KiCad,
not DRC constraints. They are deliberately not used as minimums. Clearance is a
constraint and is used.

## Supported rules

| scene rule | constraint | KiCad severity key | default |
| --- | --- | --- | --- |
| `DRC-SHORT` | physical copper | `shorting_items` | error |
| `DRC-OPEN` | physical copper | `unconnected_items` | error |
| `DRC-TRACK-WIDTH` | `track_width` | `track_width` | error |
| `DRC-CLEARANCE` | `clearance` | `clearance` | error |
| `DRC-VIA-DIAMETER` | `via_diameter` | `via_diameter` | error |
| `DRC-VIA-DRILL` | `via_drill` | `drill_out_of_range` | error |
| `DRC-VIA-ANNULAR` | `via_ring` | `annular_width` | error |
| `DRC-HOLE-SIZE` | `pth_drill`, `npth_drill`, `slot`, `npth_slot` | `drill_out_of_range` | error |
| `DRC-PTH-ANNULAR` | `pth_ring` | `annular_width` | error |
| `DRC-HOLE-HOLE` | `hole_to_hole` | `hole_to_hole` | warning |
| `DRC-HOLE-COPPER` | `hole_clearance` | `hole_clearance` | error |
| `DRC-COPPER-EDGE` | `edge_clearance` | `copper_edge_clearance` | error |
| `DRC-KEEPOUT` | keepout restrictions | `items_not_allowed` | error |
| `DRC-DISALLOW` | manufacturer disallow rule | `items_not_allowed` | error |
| `DRC-SILK-WIDTH` | `line_width` | `silk_overlap` | error |
| `DRC-SILK-TEXT` | `text_height`, `text_thickness` | `text_height` | error |
| `DRC-SILK-PAD` | `silk_clearance` | `silk_over_copper` | warning |
| `DRC-MASK-WEB` | `mask_bridge` | `solder_mask_bridge` | error |
| `DRC-MASK-COPPER` | `mask_to_copper` | `solder_mask_bridge` | error |

A project `rule_severities` entry can change a rule to `error`, `warning` or
`ignore`. Ignored findings are removed from the report and the exit code.

## Coverage policy

The DRC does not claim clean coverage for a class of check that has no
constraint. It reports incomplete when any of these is missing while the
corresponding objects exist:

- track width for routed tracks
- via diameter, drill and annular ring for vias
- plated and non-plated hole size and annular ring
- hole-to-hole spacing and hole-to-copper clearance
- copper-to-edge clearance when an outline exists
- copper clearance when more than one net is present

Unsupported pad shapes, malformed outlines and unsupported custom-rule
expressions are also reported. The `coverage` object lists evaluated rules,
checks not run and every unsupported item.

## Zone policy

Stored zone fill polygons are the default fabrication geometry. The engine
checks them for connectivity, clearance, edge distance and keepout
intersections. If a zone has no stored fill, DRC reports incomplete and asks
for a refill. If a stored fill exists, `zone fill freshness validation` is
listed under `coverage.not_run`; stale fills are not silently accepted as
verified.

`--refill-zones` runs `zone_fill.py` before connectivity and DRC. The filler:

- clips each zone outline to the board outline inset by edge clearance
- subtracts foreign copper with the effective clearance
- subtracts plated and non-plated holes with hole clearance
- subtracts copper-pour keepouts
- subtracts overlapping foreign zone outlines conservatively
- connects same-net copper solidly
- removes islands that do not reach same-net copper

Generated fills carry status `generated`, are reported in `zone_fill` with the
per-zone stored/generated area and intersection-over-union, and are used for
connectivity and clearance checks. The algorithm is `solid-clearance/1`.

Explicit limitations:

- Thermal spokes are not generated. Same-net pads and vias are connected
  solidly. The result is closer to native fill than an empty zone, but it is
  not a thermal-relief reproduction.
- Zone minimum thickness and zone priority ordering are not applied. Overlapping
  foreign zones are filled conservatively and reported.
- Islands are removed only when same-net copper exists to define connectivity.
  A zone with no same-net copper retains its islands.
- Native `.kicad_pcb` serialization is not changed. Refilling is in memory.

Measured against the stored native fills on BRD4270B, intersection-over-union
was 0.985 on F.Cu, 0.997 on B.Cu, 0.983 on In1.Cu and 0.974 on In2.Cu. The
refilled board passed the same DRC with zero findings.

Milestone 3 in [STANDALONE-DRC-PLAN.md](STANDALONE-DRC-PLAN.md) records the
remaining thermal and priority work.

## Intentional policy differences

Measured against KiCad 10.0.8 on the BRD4270B demo:

- KiCad treats netclass track width, via diameter and via drill as routing
  defaults. The standalone resolver does the same and does not emit false
  width findings when a manufacturer board minimum is still satisfied.
- KiCad does not apply netclass pad-to-pad clearance inside one footprint. The
  standalone clearance check skips those pairs; manufacturer pad-spacing rules
  still apply.
- KiCad does not apply clearance rules to pads with no assigned net. The
  standalone check skips unassigned copper pairs rather than inventing a net.
  Unassigned pads remain visible in the model.
- For pad-to-zone pairs, KiCad uses the zone pad-connection clearance. The
  standalone check does the same, and manufacturer floors can still tighten
  it.
- Silkscreen text is modelled as a conservative bounding box. Silk-to-pad
  findings are warnings because the box is larger than the drawn strokes.
- Custom mask apertures, arbitrary HDI stackups, blind and buried via approval,
  backdrilling, castellations, edge plating, press-fit, panelization, complex
  flex coverlays and the full KiCad custom-rule expression language are out of
  scope.

## Validation

```powershell
python tools/validate_drc_defects.py --output outputs/drc-defects.json
python tools/validate_drc_native.py demo/brd4270b/brd4270b.kicad_pro `
  --output outputs/drc-native.json
python tools/validate_zone_fill.py demo/brd4270b/brd4270b.kicad_pro `
  --output outputs/zone-fill.json
python tools/validate_drc_corpus.py `
  demo/brd4270b/brd4270b.kicad_pro outputs/buck/board.json `
  --manufacturer jlcpcb `
  --profile fr4-4l-o1-i0.5-standard-color-routed `
  --output outputs/drc-corpus.json
```

Measured on Windows, Python 3.12.10, KiCad 10.0.8:

| check | result |
| --- | --- |
| BRD4270B project DRC | clean, 212 pads, 463 tracks, 80 vias, 0 opens, 0 shorts |
| BRD4270B with `--refill-zones` | clean, 0 findings, IoU 0.974 to 0.997 |
| BRD4270B with built-in JLCPCB 4-layer profile | clean |
| buck converter with JLCPCB profile | clean, 44 pads, 41 tracks, 9 vias |
| DRC threshold and defect cases | 28 of 28 detected as expected |
| native baseline differential | 0 native and 0 standalone findings |
| native injected track width | both report `track_width` |
| native injected via drill | both report `drill_out_of_range` |
| native injected via annular ring | both report `annular_width` |
| refilled BRD4270B | clean, 0 findings |
| generated fill against stored fill | IoU 0.974 to 0.997 |
| selected corpus (BRD4270B and buck) | 2 boards, 0 findings, pass |

Parity results:

| design | components | pins | nets | status |
| --- | ---: | ---: | ---: | --- |
| BRD4270B | 61 | 204 | 69 | clean |
| buck converter | 14 | 35 | 8 | clean |
| compact radio | 56 | 206 | 65 | clean |

Runtime on this machine was about 5.4 s for the full BRD4270B DRC with stored
fills on a warm run, about 19 s on the first cold run, about 9.4 s with
`--refill-zones`, and about 1.4 s for the buck converter. Zone filling and
comparison alone took about 1.0 s on BRD4270B.
