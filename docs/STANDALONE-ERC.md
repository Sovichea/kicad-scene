# Standalone ERC

`scene-erc-v2` resolves schematic connectivity directly from embedded symbol
definitions, sheet instances, wires, junctions, labels and buses. It does not
run KiCad, `kicad-cli`, `pcbnew` or a native netlist exporter and has no runtime
dependencies outside the Python standard library.

The implementation lives in two layers:

| module | responsibility |
| --- | --- |
| `src/kicad_scene/connectivity.py` | parse the schematic hierarchy, resolve instance-scoped electrical nodes, expand buses and expose nets |
| `src/kicad_scene/erc.py` | apply the scene ERC profile, project settings and severities, and produce stable findings |
| `tools/validate_erc_demos.py` | compare demo connectivity and supported ERC categories with KiCad |
| `tools/validate_erc_defects.py` | deterministic defect injection for standalone and native comparison |
| `tools/validate_erc_corpus.py` | representative demo-corpus connectivity and timing measurement |

Connectivity is intentionally independent of SVG rendering, visual bounding
boxes and the geometry lint engine.

## CLI

```powershell
kicad-scene erc project.kicad_sch
kicad-scene erc project.kicad_pro --strict
kicad-scene erc project.kicad_pro --strict --format json
kicad-scene verify project.kicad_pro --erc
```

Default text output is compact. JSON output contains:

- `schema` and `profile`
- `status`: `clean`, `violations` or `incomplete`
- sheet, pin and net counts
- normalized net membership with instance-scoped aliases
- stable finding IDs, severities, affected item identities and KiCad rule names
- excluded findings and project-config diagnostics
- an explicit `unsupported` list

Exit codes are unchanged:

| code | meaning |
| ---: | --- |
| 0 | clean supported analysis |
| 1 | electrical violations |
| 2 | execution or configuration error |
| 3 | incomplete analysis in strict mode |

An unsupported construct never produces a clean result. Non-strict mode still
returns status `incomplete`, so an agent can inspect coverage before deciding
whether to fail a workflow.

## Supported connectivity

- scalar wires, junctions, T connections and endpoint crossings
- local, global and hierarchical labels
- hierarchical sheet pins, repeated sheet instances and nested hierarchy
- embedded symbol definitions, `extends` inheritance and `lib_name` fallback
- symbol rotation and mirroring with KiCad's actual transform order
- all documented pin electrical types
- multi-unit symbols, alternate unit pins and shared physical pins
- stacked pins and duplicate pin numbers
- `duplicate_pin_numbers_are_jumpers` and `jumper_pin_groups`
- modern global and local power symbols, plus legacy hidden power input pins
- no-connect markers and no-connect pin types
- bus vectors (`D[0..3]`), bus groups (`P{SDA SCL}`), prefixed groups,
  project-wide bus aliases and bus entries
- bus-to-bus member merging by member identity, independent of display prefix
- hierarchical bus connections, including aliases defined in child sheets
- unresolved project text variables
- `on_board no` symbols are retained in schematic checks and excluded from
  native netlist parity comparisons

## Supported ERC rules

The default pin-conflict matrix is KiCad's 12 by 12 default matrix. A project
`erc.pin_map` replaces it, and `erc.rule_severities` can set each KiCad rule to
`error`, `warning` or `ignore`.

| scene rule | KiCad settings key | default |
| --- | --- | --- |
| `ERC-PIN-UNCONNECTED` | `pin_not_connected` | error |
| `ERC-INPUT-UNDRIVEN` | `pin_not_driven` | error |
| `ERC-POWER-UNDRIVEN` | `power_pin_not_driven` | error |
| `ERC-OUTPUT-CONFLICT` | `pin_to_pin` | error |
| `ERC-PIN-CONFLICT` | `pin_to_pin` | matrix |
| `ERC-DUPLICATE-PIN` | `duplicate_pins` | error |
| `ERC-NC-CONNECTED` | `no_connect_connected` | warning |
| `ERC-NC-MISPLACED` | `no_connect_dangling` | warning |
| `ERC-NC-PIN` | `no_connect_connected` | warning |
| `ERC-LABEL-DANGLING` | `label_dangling` | error |
| `ERC-WIRE-DANGLING` | `wire_dangling` | error |
| `ERC-UNCONNECTED-WIRE-ENDPOINT` | `unconnected_wire_endpoint` | warning |
| `ERC-SHEET-PORT` | `hier_label_mismatch` | error |
| `ERC-DIFFERENT-UNIT-NET` | `different_unit_net` | error |
| `ERC-DIFFERENT-UNIT-VALUE` | `unit_value_mismatch` | error |
| `ERC-DIFFERENT-UNIT-FP` | `different_unit_footprint` | error |
| `ERC-UNANNOTATED` | `unannotated` | error |
| `ERC-DUPLICATE-REF` | `duplicate_reference` | error |
| `ERC-EXTRA-UNIT` | `extra_units` | error |
| `ERC-MISSING-UNIT` | `missing_unit` | warning |
| `ERC-UNRESOLVED-VARIABLE` | `unresolved_variable` | error |
| `ERC-BUS-ALIAS-CONFLICT` | `bus_definition_conflict` | error |
| `ERC-BUS-TO-NET` | `bus_to_net_conflict` | error |
| `ERC-BUS-TO-BUS` | `bus_to_bus_conflict` | error |
| `ERC-NET-NOT-BUS-MEMBER` | `net_not_bus_member` | warning |
| `ERC-BUS-ENTRY-CONFLICT` | `net_not_bus_member` | warning |
| `ERC-MULTIPLE-NET-NAMES` | `multiple_net_names` | warning |

Power and input driver checks are emitted once per net, not once per pin, and
mark all affected pins in the finding.

## Project settings and exclusions

The reader applies the supported parts of `erc` in `.kicad_pro`:

- `pin_map`, validated as a 12 by 12 matrix of 0, 1 and 2
- `rule_severities`
- `erc_exclusions` in KiCad's serialized
  `settings_key|position|main_uuid|aux_uuid|paths` form

Exclusions match by rule key and affected item UUIDs. Excluded findings are
listed separately in `excluded` and do not affect status. Invalid or unknown
settings are reported as unsupported instead of being silently ignored.

## Intentional policy differences

The profile is not a substitute for every KiCad ERC check. It follows measured
electrical behavior but keeps a smaller, deterministic policy:

- Library symbol mismatches, footprint links and filters, simulation models,
  off-grid endpoints, four-way junctions, label-multiple-wires and stacked-pin
  name syntax are out of scope.
- `isolated_pin_label` is not emitted. Existing scene tests use single-pin
  labelled nets intentionally, so this warning is left to native KiCad.
- A no-connect marker on a wire or label with no pin is accepted, matching
  KiCad 10's observed behavior. A fully isolated no-connect marker is still
  reported.
- A pin placed directly on a bus is reported as `bus_to_net_conflict`. KiCad
  10 accepts this as a bus-named net in some cases; the scene policy treats it
  as an invalid bus-to-net connection.
- Unresolved variables in net labels are reported. KiCad 10.0.8 did not report
  them for the differential fixtures used here.
- Duplicate references are retained as an ERC rule. KiCad 10.0.8 CLI did not
  report them in the injection fixtures, while the standalone engine did.
- A no-connect marker on a pin connected only through a remote label may be
  reported by the scene profile even when native KiCad does not mark it.

## Measured results

Environment: Windows, Python 3.12.10, KiCad and `kicad-cli` 10.0.8.

Generated demos, native netlist and ERC comparison:

| design | physical pins | nets | standalone findings | native partitions | native supported categories |
| --- | ---: | ---: | ---: | --- | --- |
| BRD4270B | 207 | 69 | 0 | exact | none |
| buck converter | 35 | 8 | 0 | exact | none |
| compact radio | 206 | 65 | 0 | exact | none |

Selected KiCad demo corpus. Every comparison below has zero missing or extra
physical pins and zero missing or extra normalized partitions.

| demo | sheets | physical pins | nets | findings | native supported categories | time |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| complex_hierarchy | 3 | 165 | 53 | clean | none | 0.13 s |
| ecc83-pp | 1 | 33 | 13 | clean | none | 0.04 s |
| video | 8 | 2033 | 588 | clean | none | 2.94 s |
| kit-dev-coldfire | 3 | 803 | 278 | clean | none | 1.58 s |
| RoyalBlue54L-Feather | 5 | 313 | 95 | 5 power undriven | 5 power undriven | 0.55 s |
| multichannel_mixer | 5 | 280 | 80 | 1 unconnected, 3 power undriven | same | 0.55 s |
| CM5_MINIMA_3 | 8 | 603 | 221 | clean | none | 0.90 s |

The corpus totals 4230 physical pins, 1328 nets, 7 designs and zero
connectivity discrepancies. Demo executions take about 52 to 262 ms each.

Defect injection covers 27 deterministic cases, including removed wires,
removed power flags, conflicting outputs, connected no-connect markers,
duplicate references, missing embedded symbols, accidental net merges,
missing junctions, bus membership errors, unresolved variables and hierarchical
port mismatches. All 27 are detected by the standalone engine with zero
standalone false negatives and zero standalone false positives. Native KiCad
agrees on 19 of 27; the remaining six native false negatives are the documented
policy differences above (unresolved label variables, duplicate references,
direct bus-to-pin connections and one remote-label no-connect case).

Reproduce:

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q

python tools/validate_erc_demos.py `
    --buck outputs/buck --compact outputs/radio/project `
    --native "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"

# The compact radio root is hierarchical. Inject defects into the USB child
# sheet; its sibling sheets are copied into the temporary case directory.
python tools/validate_erc_defects.py `
    --buck outputs/buck --compact outputs/radio/project/usb.kicad_sch `
    --native "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"

python tools/validate_erc_corpus.py `
    --project "C:/Program Files/KiCad/10.0/share/kicad/demos/video/video.kicad_pro" `
    --native "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
```

## Remaining limitations

- The giant `vme-wren` demo is not part of the selected acceptance corpus. It
  uses legacy per-sheet symbol-name aliases and custom library references that
  are reported as unsupported, and its netlist is therefore incomplete.
- Custom `.kicad_dru` rules and netclasses are not interpreted by ERC.
- Footprint-library consistency is limited to the footprint field carried by
  the schematic symbol.
- The connectivity engine is scalar. It does not perform analog simulation,
  current-flow analysis, RF checks or PCB copper parity.
- Bus labels with malformed syntax and bus entries that do not touch a bus are
  reported as unsupported rather than guessed.

## Handoff: standalone PCB parity and DRC

The resolved `Connectivity` object is the intended substrate for future work:

1. Export a stable netlist from `Connectivity.nets` and `Pin` identities.
2. Map PCB pads to schematic pin identities by reference and pin number.
3. Compare schematic nets with copper connectivity before running design rules.
4. Reuse the same graph for a standalone DRC connectivity pass, including
   tracks, vias, zones and net ties.
5. Keep PCB geometry checks separate from ERC policy, as the schematic engine
   now separates connectivity from rules.

The next compatibility work with measurable value is per-sheet symbol alias
resolution for legacy projects and zone-aware PCB connectivity. Additional
schematic rules should be added only when a real design or regression fixture
demonstrates a gap.
