# Native KiCad schematic acceptance

Independent KiCad 10 validation of the generated Uno-compatible hierarchy and the standalone passive sensor filter. The KiCad-independent structural checks also pass. This page records the corrected run and preserves the earlier failed run as history.

## Environment

| item | value |
| --- | --- |
| Repository | `https://github.com/Sovichea/kicad-scene` |
| Branch | `develop/agent-native-schematic` |
| Tested source commit | `38964790402c58f394758709627d328092bb3a50` |
| Operating system | Windows 11, 10.0.26300, x64 |
| KiCad CLI | `C:/Program Files/KiCad/10.0/bin/kicad-cli.exe` |
| KiCad version | 10.0.8 |

The SHA-256 hashes of every generated schematic input, intent file, project file and symbol cache are in `input-hashes.json` and embedded in `report.json`.

## Commands

```powershell
python -m pytest
node experiments/uno-synthesis/verify.mjs --write
node experiments/uno-synthesis/verify.mjs
$env:KICAD_SCENE_TEST_CATALOG = "outputs/authoring-catalog/api/v1"
node --test packages/authoring/authoring.test.mjs
python tools/verify_authoring_native.py --schematic experiments/uno-synthesis/uno-compatible.kicad_sch --intent experiments/uno-synthesis/native-intent.json --output outputs/uno-native-acceptance-final5 --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
python tools/verify_authoring_native.py --schematic experiments/sensor-filter/preview/sensor-filter.kicad_sch --intent experiments/sensor-filter/native-intent.json --output outputs/sensor-native-acceptance-final5 --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch export svg --output experiments/native-schematic-acceptance/uno/svg experiments/uno-synthesis/uno-compatible.kicad_sch
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch export svg --output experiments/native-schematic-acceptance/sensor-filter/svg experiments/sensor-filter/preview/sensor-filter.kicad_sch
python -m kicad_scene lint experiments/uno-synthesis/uno-compatible.kicad_sch --format json --no-fail
python -m kicad_scene lint experiments/sensor-filter/preview/sensor-filter.kicad_sch --format json --no-fail
python -m kicad_scene layout --paper A3
python -m kicad_scene layout "C:/Program Files/KiCad/10.0/share/kicad/template/pagelayout_default.kicad_wks" --paper A4 -o outputs/a4-page-layout.json
python -m kicad_scene lint experiments/uno-synthesis/uno-compatible.kicad_sch --page-layout "C:/Program Files/KiCad/10.0/share/kicad/template/pagelayout_default.kicad_wks"
```

## Gate status

| Gate | Uno | Sensor filter |
| --- | --- | --- |
| Native file load | **pass** | **pass** |
| Native ERC | **pass** | **pass** |
| Native netlist parity | **pass** | **pass** |
| Native SVG rendering | **pass** | **pass** |
| Page-layout reservation | **pass** | **pass** |
| Scene lint | **pass** | **pass** |
| Overall | **pass** | **pass** |

## Uno-compatible hierarchy

### Native loading

KiCad 10.0.8 loaded the root and all four child sheets and exported five native SVGs.

### ERC

Native ERC reports **0 violations**. The previous run had 282 violations: 102 errors and 180 warnings. The corrected run removes all of them without suppressing a check.

The fixes that cleared ERC were:

- Right-edge root sheet pins now serialize with angle 0. The structural verifier rejects a right-edge pin that does not use angle 0 and a left-edge pin that does not use angle 180.
- `PWR_FLAG` symbols drive `VIN` and `USBVCC`. Their value text is placed clear of adjacent wires.
- `SW1` now uses the installed stock footprint `Button_Switch_SMD:SW_Push_1TS009xxxx-xxxx-xxxx_6x6x5mm`.
- The generator emits a `.kicad_pro`, a `sym-lib-table` and an exact `symbol-cache/` for the embedded definitions. The earlier `lib_symbol_mismatch` warnings came from KiCad resolving the library names against the installed libraries because no project file was present. ERC now resolves the authored cache and reports no mismatch.
- Dense MCU and USB pin text uses a 1.0 mm font. `J5`, `J6` and `C14` fields were moved clear of pin numbers and the USB block border.

### Netlist parity

Native XML netlist parity **passes**: 54 expected partitions and 54 actual partitions, with no missing or extra partitions.

### Root cause: sheet-pin angle

The earlier root sheet serialized 52 right-edge hierarchical sheet pins with angle 180. Each pin had a 6.35 mm wire to a local label at the same y, but KiCad treated the pin as detached and reported both the pin and label as dangling. A disposable angle-0 copy reached 54/54 netlist parity, which isolated the serialization defect. The diagnostic remains at `uno/diagnostics/sheet-pin-angle-test.json`.

The generator now writes angle 0 on right edges and the verifier rejects a regression.

### Native rendering

Native SVGs are in `uno/svg/`; repository previews are in `uno/repo-svg/`. The rendering gate passes when native SVG export completes and scene lint finds no text or figure collisions. It is not a pixel-parity claim.

- The root exports the four sheet symbols and 52 sheet pins. The tall headers sheet is in the bottom-left and clear of the A3 title block.
- The child sheets export the expected symbols, wires, junctions, power symbols and hierarchical labels. Block frames sit inside the 12 mm page frame.
- Scene lint confirms the text-collision fixes near U1, U2, J3, J5, J6 and the USB block border.

### Page layout

The scene stores the default KiCad A4, A3 and A2 layouts directly. Each layout reserves the 12 mm content frame and the 110 x 34 mm bottom-right title block. The scene rules `SCH-PAGE-FRAME` and `SCH-PAGE-TITLE` use those stored regions, and the authoring layer uses the same reservation before serialization.

The root A3 sheet now places the headers sheet in the bottom-left slot. The previous bottom-right placement extended to `256.54 mm` and overlapped the title block that starts at `253 mm`. The MCU, USB and power block frames were also pulled inside the page margin. The MCU bypass capacitors moved down to keep the block title, power text and frame line separate.

The final Uno layout adds a two-grid (100 mil) inset to every child-sheet drawing and every root sheet slot on both axes. The block frames now start at `15.24 mm` from the page edge, with the frame and title-block reservations still clear.

Custom drawing sheets can be converted with:

```powershell
python -m kicad_scene layout custom.kicad_wks --paper A4 -o layout.json
python -m kicad_scene lint schematic.kicad_sch --page-layout custom.kicad_wks
```

The converter reads the worksheet margins, frame rectangles and title-block rectangle. `build` and `lint` accept `--page-layout` so a custom sheet is used by the same audit rules.

## Passive sensor filter

### ERC

Native ERC reports **0 violations**. The fixture is a passive attenuator with no power source, so `PWR_FLAG` is placed on `GND` to document the intentional ground reference. The flag does not add a power source or change the netlist.

### Netlist parity

Native XML netlist parity **passes**: 3 expected partitions and 3 actual partitions, no missing or extra partitions. The mirrored input connector and the eight intentional no-connects are represented correctly.

### Native rendering

The native SVG is in `sensor-filter/svg/`; the repository preview is in `sensor-filter/repo-svg/`. The mirrored J2 connector faces the divider, and scene lint reports no text collisions or border crossings.

## Scene warning classification

The current tree has **0 scene findings** for both fixtures. That includes the new `SCH-PAGE-FRAME` and `SCH-PAGE-TITLE` checks against the stored A4/A3/A2 layouts.

The previous Uno run had 30 warnings:

| class | count | resolution |
| --- | ---: | --- |
| Hidden power pin anchor false positive | 20 | The dangling-wire rule now counts hidden power pins as connectivity anchors, matching native KiCad connectivity. |
| Visual readability defect | 10 | Dense pin text was reduced, fields were moved and USB port stubs were shortened. |

An intermediate regeneration also exposed two text-over-wire errors from the first `PWR_FLAG` placement. Those flags were moved, and the final lint is clean. The previous classifications are preserved in `uno/scene-warnings-before-fix.json`.

## Remaining limits

- Both designs are proof-of-concept schematics. No PCB is generated and neither is released for fabrication.
- The `SW1` footprint is an installed stock tactile switch land pattern. Package suitability and mechanical fit were not qualified.
- The sensor fixture remains a passive test circuit. Its `PWR_FLAG` documents ground reference only.
- Native acceptance requires an installed compatible KiCad CLI. The structural checks remain independent.

## Before-fix evidence

The earlier failed run is preserved:

- `report-before-fix.json`
- `README-before-fix.md`
- `uno/before-fix/` with acceptance, ERC, netlist, logs and native SVGs
- `sensor-filter/before-fix/` with acceptance, ERC, netlist, logs and native SVGs

## Evidence layout

```text
experiments/native-schematic-acceptance/
  README.md
  report.json
  input-hashes.json
  page-layouts.json
  report-before-fix.json
  README-before-fix.md
  uno/
    acceptance.json
    erc.json
    native-netlist.xml
    scene-warnings.json
    scene-warnings-before-fix.json
    diagnostics/sheet-pin-angle-test.json
    logs/
    svg/                    native KiCad exports
    repo-svg/               repository preview exports
    before-fix/
  sensor-filter/
    acceptance.json
    erc.json
    native-netlist.xml
    scene-warnings.json
    logs/
    svg/                    native KiCad export
    repo-svg/               repository preview export
    before-fix/
```
