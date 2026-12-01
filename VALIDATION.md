# Validation

This page separates **measured validation** from the design claims. Every check
here is reproducible from the repository; generated artifacts stay under
`outputs/` and are ignored by Git.

## Environment

| item | value |
| --- | --- |
| OS | Windows |
| Python | 3.12.10 (runtime), KiCad 10.0.8 bundled Python (oracle) |
| KiCad | 10.0.8 |
| pcbnew | 10.0.8 |
| project | `esp32h2-obd2-ct200h`, 8 schematic sheets + 1 board |

All geometry checks are headless. The only images used during validation are
the SVG exports that provide an independent text-box oracle; the review tool
itself never rasterises a design.

## CT200h project

Command:

```powershell
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/validate_project.py `
    --project C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro `
    --output outputs/validation-ct200h
```

### Scene and geometry

| check | method | result |
| --- | --- | --- |
| Documents loaded | 8 sheets + board | 9 |
| Scene items | every parsed item | 4,920 |
| Parse errors | exception log | 0 |
| Visible pin endpoints | transformed pin endpoint vs wire/junction/label/pin geometry | **425 / 425** |
| Pad positions | native parse vs `pcbnew.GetPosition()` | **381 / 381**, max error **0.000000 mm** |
| Visible board references | native text box vs `pcbnew.GetEffectiveTextShape()` | **57 / 57**, max error **0.003947 mm** |
| Board outline | native vs `pcbnew.GetBoardEdgesBoundingBox()` | 53.05 × 45.05 mm, identical |

The pad comparison covers every pad in the project, including the custom
ESP32-H2 thermal pattern and the unnamed mechanical pads.

### DRC agreement

`kicad-cli pcb drc --schematic-parity --format json` produced 27 violations.
The tool reproduces all 27 by rule and item UUID:

| DRC type | kicad-scene rule | DRC count | matched |
| --- | --- | ---: | ---: |
| `clearance` | `PCB-PAD-PAD` | 12 | 12 |
| `drill_out_of_range` | `PCB-DRILL-RANGE` | 9 | 9 |
| `hole_clearance` | `PCB-HOLE-CLEARANCE` | 4 | 4 |
| `silk_edge_clearance` | `PCB-SILK-EDGE` | 2 | 2 |
| **total** | | **27** | **27** |

The project has no routed tracks or vias, so the track rules are exercised by
the synthetic tests and the KiCad demo corpus instead.

### Text overlap agreement

The SVG export contains path geometry for every visible text item. Deduplicated
by `(text, x, y)`, the whole project has **3** pairs of text boxes that overlap
by more than 0.03 × 0.03 mm. The tool reports exactly those 3:

| sheet | text A | text B | overlap |
| --- | --- | --- | --- |
| OBD-II and CAN | J1962 description | pin name `GND` | 2.53 × 0.39 mm |
| OBD-II and CAN | J1962 description | pin number `5` | 0.66 × 1.03 mm |
| OBD-II and CAN | J1962 description | pin number `13` | 1.51 × 1.03 mm |

No extra pairs and no missed pairs. This is the strongest check of the pin-name
and pin-number geometry: those 3 overlaps do not exist anywhere else in the
exported graphics.

### Other findings

The full run reports 35 findings:

- 27 DRC-equivalent board findings (above)
- 3 SVG-equivalent schematic text overlaps (above)
- 1 text over a wire (the `TCAN3403DDFRQ1` value at a wire stub)
- 1 text over a neighbouring resistor body (`39.2 kΩ 1%`)
- 3 informational footprint overhangs (J1 body, U9 antenna, AE1 feed)

The 3 overhangs are intentional; they are classified `info`, not defects.

## Token cost

Measured on the same project with `kicad-scene tokens ... --near U9`:

| surface | characters | estimated tokens |
| --- | ---: | ---: |
| index | 1,720 | 430 |
| findings (35) | 8,808 | 2,202 |
| zoom around U9 | 3,763 | 941 |
| full scene DSL | 326,412 | 81,603 |
| full scene JSON | 1,915,727 | 478,932 |

The estimate is `ceil(characters / 4)`. It is useful for comparing surfaces,
not for predicting a provider's exact bill. The practical loop is the first
three rows; the last two are the cache and diff base.

## Changed-area review

`review` compares two `scene.json` snapshots and classifies each finding as
new, worsened, improved, resolved or unchanged. Identity is based on the rule
and item UUIDs, so measurement changes match instead of appearing as a pair of
new and resolved findings. The default text output shows new and worsened
details, counts the rest, and always reports regressions outside the scope.

Acceptance fixtures live in `tests/fixtures/review/`:

```powershell
python -m pytest -q tests/test_review.py
python -m kicad_scene review tests/fixtures/review/before.json `
    tests/fixtures/review/after.json --ref SW3 --known-overhang J1 --tokens
```

| fixture check | result |
| --- | --- |
| same finding ID, clearance 0.12 → 0.08 mm | **worsened** |
| moved SW3 introduces a finding against unchanged F1 | **new**, detail lists `SW3.1 / F1.1` |
| moved SW3 clears the old SW3/J1 finding | **resolved** |
| unrelated U9 regression outside scope | visible in the **outside scope** summary |
| known J1 overhang | reported as **known overhang**, not masked |
| area findings | shown in **mm²** with 0.01 mm² tolerance |

On the CT200h parking-disconnect change (board-only snapshots, `6d8070c^` →
`6d8070c`), scoped to SW3:

| metric | result |
| --- | --- |
| findings | 30 → 25 |
| scoped | new 0, unchanged 3, known overhang SW3 |
| outside scope | resolved 6, unchanged 21 |
| focused text | 71 tokens |
| full lint text | 1,491 tokens |
| ratio | **4.8%** |
| `--changed` scope | 90 tokens, **6.0%** |

The final commit has no new pad or silkscreen regressions around SW3; the
intermediate clipping cases described in the handoff are covered by the
fixtures, which exercise a new finding against an unchanged neighbour and a
resolved finding at the old location.

## Development cycle V1–V6

The current cycle is tracked in `CHECKPOINT.md`; the saved brief is
`docs/DEVELOPMENT-INSTRUCTIONS.md`.

```powershell
python -m pytest -q
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/validate_project.py `
    --project C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro `
    --output outputs/checkpoint-final/validation-ct200h
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py `
    --board demo/brd4270b/brd4270b.kicad_pcb --ref C12 --at 55,40 --rotation 90
python tools/benchmark_queries.py
```

| checkpoint | result |
| --- | --- |
| unit suite | **128 passed** |
| project resolution | stem match, explicit sheet, schematic-only, board-only, ambiguity and missing-sheet tests |
| project rules | CLI > netclass/board rules > defaults; unsupported custom netclasses/`.kicad_dru` reported |
| geometry regressions | track crossing keepout, copper in cutout, concave outline, rotated text, incompatible layers, blind via |
| analysis/strict | incomplete scene reported; exit codes 3 and 4 tested |
| snapshot schema | `kicad-scene/2`, source fingerprints, rules, coordinates, legacy warning, schema rejection |
| semantic changes | net, layer, primitive-with-same-box and movement detection |
| spatial queries | analytical nearest/distance fixtures; valid space candidates; no-candidate and determinism tests |
| probe | translation/rotation and child transforms; source unchanged; C12 translation and 90° rotation match native pcbnew |
| suggestions | candidates resolve target and add no regressions; deterministic; source unchanged |
| native verification | demo ERC/DRC **0/0**; CT200h clean snapshot 0/0; current dirty tree ERC 0 with native DRC association exercised; missing-tool diagnostic |

Deterministic query benchmark on the stable BRD4270B demo (five-result outputs):

| surface | est tokens | seconds |
| --- | ---: | ---: |
| nearest | 76 | 0.003 |
| distance | 34 | 0.000 |
| space | 79 | 0.321 |
| probe | 474 | 0.000 |

The CT200h checkout changed externally during the cycle (dirty working tree,
components outside the outline). Queries were exercised there, but its numbers
are not a stable regression baseline. `BENCHMARK.md` explains the V7
prerequisites.

`V7` AI-agent trials are not available in this environment; the deterministic
query benchmark is recorded in `BENCHMARK.md`. The 30% iteration/context
targets remain unverified rather than being presented as measured results.

## Demo: BRD4270B-inspired radio board

A complete generated design lives in `demo/brd4270b`: EFR32FG25 915 MHz radio,
label-driven schematic, 0402 passives, 4-layer JLCPCB stackup, routed board,
zones and 3D models. The demo README records the scope and deviations.

```powershell
python demo/brd4270b/gen_schematic.py
& "C:/Program Files/KiCad/10.0/bin/python.exe" demo/brd4270b/gen_pcb.py --route --passes 30
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch erc --format json -o demo/brd4270b/outputs/erc.json demo/brd4270b/brd4270b.kicad_sch
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" pcb drc --format json -o demo/brd4270b/outputs/drc.json demo/brd4270b/brd4270b.kicad_pcb
```

| check | result |
| --- | --- |
| ERC | **0** violations |
| DRC | **0** violations, **0** unconnected items |
| `kicad-scene lint` schematic | no findings |
| `kicad-scene lint` board | 0 errors/warnings, 2 info (intentional SMA/USB edge-connector overhangs) |
| Schematic ↔ PCB parity | **172** connected pins, no missing or wrong pads |
| 3D models | **61 / 61** present; STEP export resolves every model |
| Board | 80 × 60 mm, 4 layers, 1.6 mm, 61 footprints, 216 pads, 35 nets, 463 tracks, 80 vias, 4 zones |

The board uses a 0.1 mm clearance and a 0.2 mm hole rule (0.2 mm drill,
0.45 mm via). The tool's default PCB clearance is wider, so the demo is
reviewed with:

```powershell
python -m kicad_scene lint demo/brd4270b/brd4270b.kicad_pcb `
    --clearance 0.1 --copper-edge 0.3 --hole-clearance 0.2 `
    --hole-to-hole 0.2 --min-drill 0.2
```

Measured review cost:

| surface | schematic | board |
| --- | ---: | ---: |
| index | 43 | 48 |
| findings | 3 | 102 (2 info) |
| report | 351 | 471 |
| scene DSL | 21,003 | 22,571 |
| scene JSON | 105,582 | 154,747 |

The authoring estimate in `demo/brd4270b/README.md` is ~25–35k tokens for the
schematic and ~30–45k for the board, assuming the generated files stay out of
context and the agent works from `parts.py`, the generators and the tool's
findings/zooms.

## Stress corpus

### KiCad demos

Command:

```powershell
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos" --output outputs/stress-demos-final
```

| metric | result |
| --- | ---: |
| targets | 89 (36 projects, 23 footprint libraries, 28 symbol libraries, 2 loose footprints) |
| loaded without exception | **89 / 89** |
| scene items | 663,320 |
| findings | 14,541 |
| per-file parse errors | 9 before the final parser fixes (see below) |
| slowest project | 379,470 items, 31 s |
| typical project | under 2 s |

The corpus includes legacy 5.x `(module ...)` footprints, nested hierarchies,
huge BGA boards, PCB-only projects and art footprints.

### KiCad stock libraries

Command:

```powershell
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/symbols" `
    --output outputs/stress-stock-final
```

| metric | result |
| --- | ---: |
| targets | 1,591 |
| loaded without exception | **1,591 / 1,591** |
| scene items | 194,473 |
| per-file parse errors | 0 |
| slowest | 2.4 s (1,926-pad Xilinx BGA footprints) |

The stock run is a parser stress test, not a defect count: stock libraries
deliberately leave fields at the symbol origin, use unnumbered mechanical
pads, and include board-only graphics. Those are reported as `info`/`warn`
and are documented as a known noise class.

### Parser fixes found by the stress runs

| issue | example | fix |
| --- | --- | --- |
| Legacy 5.x footprint modules | `(module ...)` | accepted alongside `(footprint ...)` |
| Locked-state token in a position | `(at 10.8 7.1 unlocked)` | tolerant numeric reader |
| PCB-only project | `microwave.kicad_pro` | project loader falls back to the board |
| Missing UUIDs in stock footprints | all pads/text had `uid=""` | deterministic fallback IDs |
| Zones with singular layer | `(layer "B.Cu")` | read both `layer` and `layers` |
| Keepout permissions | `(keepout (tracks allowed) ...)` | only disallowed item types are checked |
| Absolute pad orientation | rotated USB-C pads | pad shape angle is the stored angle |

## Part-library review

`kicad-scene lib` and `kicad-scene part` on the project's own libraries:

| part | check | result |
| --- | --- | --- |
| `L76KB-A58` ↔ `Quectel_L76K` | 18 symbol pins, 18 pads | parity ok |
| `LC76GABMD` ↔ `Quectel_LC76G` | 28 symbol pins, 28 pads | parity ok |
| `J1962_Type_A_Male` ↔ `Macchina_CCBDM205` | 16 symbol pins, 16 pads | parity ok |
| `ESP32-H2-MINI-1` | 53 symbol pins, 61 pads with pad 49 repeated 9× | reported as `FP-PAD-DUP` info |

The symbol review reports the issues that motivated the feature:

- 12 symbols store Reference and Value at the same `(0, 0)` anchor
  (`SYM-FIELD-STACK`).
- `LC76GABMD` and `L76KB-A58` leave a long Datasheet URL visible
  (`SYM-FIELD-VISIBLE`); it overlaps the value and pin names.
- `TCAN3403DDFRQ1` value text crosses the `RXD` pin name.
- `J1962_Type_A_Male` value text crosses the `GND` pin name.
- `Decoupling_C` and `Link_R` have no footprint assignment (generic symbols).
- The two antenna feed lands have no courtyard and no 3D model; the
  `TI_RPE0009A` has two unnumbered mechanical pads.

None of these were found by rendering; all are derived from geometry.

## Known limitations and noise

- **No connectivity solver.** ERC and netlist export remain KiCad's job.
- **Stable finding IDs rely on item UUIDs.** A moved item keeps its identity,
  but an item whose UUID is regenerated (for example, a fallback ID in a
  malformed file) can appear as resolved plus new rather than moved.
- **Changed-area review compares snapshots.** Rebuild both `scene.json` files
  after an edit; the review does not read the KiCad files directly.
- **No zone fill or return-path analysis.** Keepout permissions are honoured,
  but filled copper is not modelled.
- **Vertical pin names in library symbols** use the same placement rule as
  horizontal pins; a small number can be offset by a few tenths of a
  millimetre. Schematic pin names and numbers are validated against the SVG
  overlap oracle.
- **Stock-library defaults.** Fields stored at `(0, 0)` are autoplaced by the
  KiCad symbol editor. They are reported, but are not necessarily defects in a
  stock library.
- **Board-only art footprints** (logos, fiducials) skip component-specific
  rules.
- **Text below a minimum height** is disabled by default; pass
  `--min-silk-text 0.8` to enable the project rule.
- **Track clearance** includes the track half-width. Track-to-via and
  track-to-pad results on the demo boards are therefore slightly more
  conservative than a centreline comparison.

## Reproduce the full validation

```powershell
$kicadPy = "C:/Program Files/KiCad/10.0/bin/python.exe"
& $kicadPy tools/validate_project.py `
    --project C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro `
    --output outputs/validation-ct200h

python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos" --output outputs/stress-demos-final
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/symbols" --output outputs/stress-stock-final
```

`outputs/validation-ct200h/validation.json` contains the raw numbers, and the
stress directories contain one JSON record per target plus a Markdown summary.
