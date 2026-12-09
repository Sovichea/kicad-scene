# Standalone PCB verification and DRC

> Historical evidence: measurements and commands referring to the retired original radio or experiments apply to the [archived revision](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef), not the current demo layouts. Use `kicad-scene generate all demo/<name>` for current demo generation; `tools/build_demo.py` remains the shared builder.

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
| `src/kicad_scene/zone_fill.py` | thermal, priority-aware rigid-PCB zone filling and fill verification |
| `src/kicad_scene/fill_io.py` | native and internal fill serialization plus freshness evidence |
| `src/kicad_scene/pcb_export.py` | deterministic native `.kicad_pcb` export from `pcb-geometry/1` |
| `src/kicad_scene/constraint_bundle.py` | compact resolved constraints for authoring and routing |
| `src/kicad_scene/authoring_constraints.py` | candidate track and via evaluation with final rules |
| `tools/validate_drc_defects.py` | deterministic threshold and defect injection |
| `tools/validate_drc_native.py` | native KiCad DRC differential across supported rule families |
| `tools/validate_zone_fill.py` | compare generated fills with stored native fills |
| `tools/validate_drc_corpus.py` | run a selected board corpus with optional native comparison |
| `tools/validate_independent_workflow.py` | end-to-end standalone authoring, fill and native acceptance |
| `tools/benchmark_standalone_drc.py` | phase timing and peak-memory measurement |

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
kicad-scene drc project.kicad_pro --require-current-zones --strict
kicad-scene verify project.kicad_pro --drc --refill-zones

# serialize generated fills into a new editable native board
kicad-scene fill project.kicad_pcb -o filled.kicad_pcb `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed

# default Freerouting with explicit intent and authoritative DRC acceptance
kicad-scene route board.json --intent routing-intent.json `
  -o routed.json --report routing-report.json
kicad-scene fill routed.json -o routed-filled.json

# export an internal authoring board as a native KiCad project
kicad-scene export-native board.json -o project.kicad_pcb `
  --schematic project.kicad_sch --project project.kicad_pro

# resolved constraints for placement and routing candidates
kicad-scene constraints project.kicad_pro --manufacturer jlcpcb `
  --profile fr4-4l-o1-i0.5-standard-color-routed -o constraints.json
kicad-scene constraints project.kicad_pro --check constraints.json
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

Within a manufacturer profile, specific conditional or layer rules form a
higher tier than global rules. The strongest minimum in the most specific
applicable tier wins, so a via-to-via rule can replace a general hole-to-hole
floor. Project and manufacturer policies are then combined, with the stronger
minimum or tighter maximum winning. Manufacturer floors cannot be weakened by
project or CLI values.

Netclass track width, via diameter and via drill are routing defaults in KiCad,
not DRC constraints. They are deliberately not used as minimums. Clearance is a
constraint and is used.

The same resolver produces `kicad-scene-constraint-bundle/1` for authoring.
`authoring_constraints.check_track` and `check_via` evaluate candidate geometry
against the final track, clearance, via, annular-ring, hole, edge and keepout
rules. The JavaScript `Board` accepts the same bundle and rejects tracks, vias
and placements below the resolved limits. The routing experiment adapter uses
the same bundle, so a route valid under a standard profile can be rejected
under a stricter profile before final DRC.

Each bundle carries a deterministic fingerprint over the board rules, net
classes, manufacturer profile, dataset version, stackup and resolved rule list.
`kicad-scene constraints ... --check bundle.json` returns exit code 3 when the
saved bundle is stale. Authored `pcb-geometry/1` boards may record the
fingerprint; final DRC reports `constraints_freshness: stale` and marks the
analysis incomplete if the current project or manufacturer configuration no
longer matches.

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
intersections. A stored fill without matching evidence is reported as
freshness `unknown`; it is not presented as proven current. Missing fills make
DRC incomplete. `--require-current-zones` turns unknown or stale evidence into
incomplete verification, while `--refill-zones` generates and verifies current
copper immediately.

`zone_fill.py` now handles:

- solid, thermal and explicitly disconnected pad connections
- pad-level and footprint-level zone-connection overrides
- thermal gap, spoke width and four cardinal spokes, clipped by foreign copper,
  holes, keepouts and the board boundary
- THT-thermal mode, zone-level connection mode and connection clearance
- overlapping zone priority and deterministic equal-priority ordering
- minimum copper width with connectivity preservation checks
- island removal modes: always remove, never remove and area threshold
- fill verification for validity, containment, clearance, keepouts, thermal
  contact, solid contact, priority, minimum width and required connectivity

A thermal pad receives a clearance ring and actual geometric spokes. If no
spoke reaches same-net fill, `ZONE-THERMAL` is reported for that pad. It is not
silently replaced with a solid connection.

Generated fills carry status `generated`, per-pad connection records, findings,
priority order, a deterministic fingerprint and stored/generated area
comparison. The fingerprint covers zone definitions, board outline, cutouts,
pads, tracks, vias, holes, keepouts, effective rules, manufacturer profile,
stackup and filler algorithm. Evidence is written beside serialized boards as
`<board>.kicad-scene-fill.json`.

`kicad-scene fill` writes a new board and sidecar, reloads the result, checks
freshness, connectivity and DRC, and never overwrites the source unless the
output path is the same and `--force` is used. Native `.kicad_pcb` files are
patched textually so unrelated syntax remains unchanged. Internal
`pcb-geometry/1` regions retain their outline and gain generated `fills`.

Explicit limitations:

- Thermal spokes are fixed to four cardinal directions. Automated spoke
  minimization and non-cardinal spoke selection are not implemented.
- Zone priority is deterministic by priority then zone ID. Native equal-priority
  behavior is not guaranteed to match exactly.
- Native filled polygons encode holes as doubled zero-width bridge edges.
  The reader removes those topological seams and recovers the copper rings.
  The serializer verifies area and topology at native 1 nm coordinate precision;
  the internal JSON contract stores explicit holes. Old slit-based fills are
  marked stale by the algorithm version and require a refill.
- Minimum width uses a geometric opening. Connectivity is checked across the
  full same-net copper network. If the opening would split required pads, a
  `ZONE-MIN-WIDTH` finding is emitted and the connected fill is retained. The
  zone is not reported as clean while that conflict remains.
- Undersized thermal spokes are widened to the zone minimum width before the
  width pass. Island removal is likewise reverted if it would split connected
  pads.

Measured against stored native fills on BRD4270B, intersection-over-union is
0.9998 on F.Cu, 0.9999 on B.Cu, 0.9999 on In1.Cu and 0.9999 on In2.Cu. The
refilled BRD4270B board is clean in standalone DRC. The historical slit-based serialization produced one advisory native copper-sliver
warning. This is not a benchmark of the new zero-width contour serializer;
native KiCad verification of the new serializer remains required.

Bounded routing, kernel packaging, explicit intent and candidate acceptance are
documented in [ROUTING.md](ROUTING.md).

## Native export

`kicad-scene export-native` writes a native `.kicad_pcb` from a
`pcb-geometry/1` board. It exports pads, tracks, vias, zone outlines and
generated fills, keepouts, outline, net table and optional schematic and
project files.

When the authored board records a native footprint definition, the exporter
embeds that full definition: pads, drills, slots, mask and paste layers, custom
primitives, graphics, courtyards, local zones, 3D model references and
properties. It rewrites only placement, reference/value text, pad angles, net
assignments and UUIDs. A hash check rejects a board whose embedded definition
no longer matches the recorded catalog hash. Project-local footprint libraries
are generated under `libraries/footprints/*.pretty` with an `fp-lib-table`, and
the original `Library:Footprint` identity is preserved.

Schematic `lib_symbols` are extracted into `libraries/symbols/*.kicad_sym`
files with a matching `sym-lib-table`. This makes native ERC resolve the same symbol
definitions that were authored instead of comparing against a newer installed
library.

If a native definition is missing, export fails by default. The
`--allow-placeholder-footprints` flag is an explicit diagnostic fallback and
the report lists every missing reference.

The complete buck workflow starts from the pinned catalog and authored
generator, runs netlist, ERC, parity, constraint export, DRC, native export,
standalone fill, final parity and final DRC without KiCad. Native KiCad ERC and
DRC are then run as separate gates. The final board loads with zero unconnected
items, native ERC is clean, and native DRC reports only advisory silkscreen
warnings.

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
- KiCad trusts stored zone fill geometry for pad-to-zone clearance. Stored
  fills are therefore not re-judged against the current zone connection
  clearance. Generated fills are verified before serialization.
- Copper text and decorative copper graphics are treated as fabrication copper
  for clearance and fill but are excluded from electrical connectivity, matching
  observed KiCad DRC behavior.
- Silkscreen and copper text use measured stroke-font ink boxes. Text findings
  remain bounded because mirroring and complex justification are simplified.
- The earlier external-corpus differences were traced to board pad angles and
  drill offsets being interpreted as footprint-relative or as hole-only moves.
  Complex_hierarchy is clean after correction. StickHub has two exact
  measurements at 0.14951 mm against a 0.15 mm requirement; native KiCad
  suppresses them through its 0.005 mm maximum-error setting.
- Clearance measurements involving bounded geometry within the documented
  0.005 mm error are reported as `near_misses` and make strict verification
  incomplete. Exact geometry is checked without that band; a below-limit exact
  measurement remains a finding.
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
python tools/validate_independent_workflow.py `
  --author --catalog https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ `
  --output outputs/workflow --native "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
```

Measured on Windows, Python 3.12.10, Shapely 2.2.0 and KiCad 10.0.8:

| check | result |
| --- | --- |
| BRD4270B project DRC | clean, 212 pads, 463 tracks, 80 vias, 0 opens, 0 shorts |
| BRD4270B with `--refill-zones` | clean, 0 findings, IoU 0.9998 to 0.9999 |
| BRD4270B with built-in JLCPCB 4-layer profile | clean |
| buck converter with JLCPCB profile | clean, 44 pads, 41 tracks, 9 vias |
| routed compact radio with JLCPCB profile | clean, 219 pads, 331 tracks, 113 vias, 0 opens, 0 shorts |
| placement compact radio | 47 open nets and 4 hole-size findings, retained as placement artifact |
| DRC threshold and defect cases | 28 of 28 detected as expected |
| native DRC matrix | 15 of 15 cases agree on normalized family |
| generated fill against stored fill | IoU 0.9998 to 0.9999 |
| selected corpus (BRD4270B and buck) | 2 boards, 0 findings, pass |
| complete authored buck workflow | pass; native ERC 0, native DRC 0 unconnected, 10 advisory silk warnings |

Parity results:

| design | components | pins | nets | status |
| --- | ---: | ---: | ---: | --- |
| BRD4270B | 61 | 204 | 69 | clean |
| buck converter | 14 | 35 | 8 | clean |
| routed compact radio | 56 | 206 | 65 | clean |

Native DRC matrix cases: baseline, track width, via drill, via annular ring,
clearance, hole-to-hole, hole-to-copper, copper-to-edge, PTH drill, slot,
keepout, open, short, silkscreen and conditional manufacturer via rule.

External corpus, 2026-12-04:

| board | layers | pads | tracks | vias | standalone | native | status |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| microwave | 2 | 8 | 0 | 0 | clean | 24 library warnings | accepted geometry |
| ecc83-pp_v2 | 2 | 34 | 53 | 0 | clean | clean | accepted |
| pic_programmer | 2 | 247 | 370 | 6 | clean | clean | accepted |
| complex_hierarchy | 2 | 165 | 365 | 0 | clean | 5 silk warnings | accepted geometry |
| StickHub | 2 | 274 | 1293 | 87 | 2 exact clearance findings, 169 bounded near misses | clean | tolerance difference, incomplete strict result |
| One-Air-Max | 4 | 655 | 1654 | 410 | 458 | 478 | historical, not revalidated |
| tinytapeout-demo | 4 | 753 | 2143 | 405 | 91 plus open outline | 742 | historical, incomplete |

The StickHub short and complex-hierarchy clearance differences were caused by
the pad-angle and drill-offset defects described above. StickHub now shows two
real 0.14951 mm measurements and 169 bounded measurements inside the geometry
uncertainty band. Those are reported, not silently accepted. One-Air-Max and
tinytapeout remain historical observations and are not presented as accepted.

Runtime with `tracemalloc` enabled: BRD4270B model 1.24 s, constraints 0.001 s,
connectivity 0.31 s, DRC 12.6 s, zone fill 8.5 s, native serialization 5.0 s,
peak 23.3 MB. Buck converter model 0.03 s, connectivity 0.03 s, DRC 0.39 s,
zone fill 0.05 s, serialization 0.003 s, peak 1.4 MB. Without tracing, stored
fill DRC is about 5.4 s warm and 19 s cold; the difference is measurement
overhead and cache state.
