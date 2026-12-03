# Native KiCad schematic acceptance

Independent KiCad 10 validation of the generated Uno-compatible hierarchy and the standalone passive sensor filter. The KiCad-independent structural checks passed before this run. This page records what KiCad itself accepts and rejects.

## Environment

| item | value |
| --- | --- |
| Repository | `https://github.com/Sovichea/kicad-scene` |
| Branch | `develop/agent-native-schematic` |
| Tested source commit | `d48ebb3` |
| Operating system | Windows 11, 10.0.26300, x64 |
| KiCad CLI | `C:/Program Files/KiCad/10.0/bin/kicad-cli.exe` |
| KiCad version | 10.0.8 |

## Commands

```powershell
python tools/verify_authoring_native.py --schematic experiments/uno-synthesis/uno-compatible.kicad_sch --intent experiments/uno-synthesis/native-intent.json --output outputs/uno-native-acceptance --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
python tools/verify_authoring_native.py --schematic experiments/sensor-filter/preview/sensor-filter.kicad_sch --intent experiments/sensor-filter/native-intent.json --output outputs/sensor-native-acceptance --kicad-cli "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch export svg --output experiments/native-schematic-acceptance/uno/svg experiments/uno-synthesis/uno-compatible.kicad_sch
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch export svg --output experiments/native-schematic-acceptance/sensor-filter/svg experiments/sensor-filter/preview/sensor-filter.kicad_sch
python -m kicad_scene lint experiments/uno-synthesis/uno-compatible.kicad_sch --format json --no-fail
```

## Gate status

| Gate | Uno | Sensor filter |
| --- | --- | --- |
| Native file load | **pass** | **pass** |
| Native ERC | **fail** | **fail** |
| Native netlist parity | **fail** | **pass** |
| Native SVG rendering | **partial** | **partial** |
| Scene warning classification | **pass** | **not applicable** |
| Overall | **fail** | **fail** |

## Uno-compatible hierarchy

### Native loading

KiCad 10.0.8 loaded the root and all four child sheets. The root exported a hierarchical KiCad XML netlist and five native SVGs: the root plus the power, MCU, USB and headers sheets.

### ERC

The native ERC reports **282 violations: 102 errors and 180 warnings**.

| severity | type | count |
| --- | --- | ---: |
| error | `label_dangling` | 52 |
| error | `pin_not_connected` | 48 |
| error | `power_pin_not_driven` | 2 |
| warning | `lib_symbol_mismatch` | 86 |
| warning | `unconnected_wire_endpoint` | 52 |
| warning | `isolated_pin_label` | 41 |
| warning | `footprint_link_issues` | 1 |

The two power errors are `U3.VI` and `U2.UVCC`, both undriven power inputs. The `lib_symbol_mismatch` warnings are expected for the embedded selected legacy symbol definitions and presentation-only pin-name overrides. The `SW1` footprint warning is a real native library resolution issue: `SW_Push_1P1T_NO_6x6mm_H9.5mm` is not present in the installed `Button_Switch_SMD` library.

### Netlist parity

Native XML netlist parity **fails**:

| item | value |
| --- | ---: |
| expected partitions | 54 |
| actual partitions | 81 |
| missing expected partitions | 25 |
| extra partitions | 52 |
| extra partitions that are single pins | 41 |

The extra single-pin partitions are the root ports and the connector or MCU pins that should have been joined through the hierarchy.

### Root cause: sheet-pin angle

The root sheet serializes **52 right-edge hierarchical sheet pins with angle 180**. Each pin has a 6.35 mm wire from the pin coordinate to a local label at the same y. KiCad reports both the pin and the label as dangling, even though the coordinates coincide. A known-good KiCad 10 root uses **angle 0** for right-edge sheet pins.

A disposable copy with only the 52 angles changed from 180 to 0 was validated:

| check | original | angle-corrected copy |
| --- | ---: | ---: |
| native netlist partitions | 81 | **54** |
| missing partitions | 25 | **0** |
| extra partitions | 52 | **0** |
| native ERC errors | 102 | **2** |
| native ERC warnings | 180 | **87** |

The corrected copy still has the two `power_pin_not_driven` errors, 86 library mismatches and one footprint warning. The angle change is therefore the cause of the hierarchy and netlist failure. The source experiment was not modified; the diagnostic copy is under `outputs/uno-angle-test` and is not committed. See `uno/diagnostics/sheet-pin-angle-test.json`.

### Native rendering

Native SVGs are in `uno/svg/`; repository previews are in `uno/repo-svg/`. Both sets were rasterized with `cairosvg` and inspected as side-by-side composites. The comparisons are not pixel-identical because the repository renderer and KiCad use different stroke, font and page-scaling defaults.

Findings:

- The child sheets show the expected symbols, wires, junctions, power symbols and hierarchical labels. The root shows the four sheet symbols and their pins.
- The native root plot visually confirms the unconnected hierarchy: the sheet pins and labels sit at the page edges with only short stubs. The angle test proves the electrical disconnect.
- Text is denser and smaller at A3 page scale than in the cropped repository previews. The MCU and USB sheets remain traceable when zoomed.
- The scene reports seven `SCH-TEXT-TEXT` overlaps and three `SCH-TEXT-GRAPHIC` crossings. The native render shows the same dense text near U1, U2, J3 and the USB block border. These are visual readability defects, not electrical findings.
- No clipping of symbol bodies or page borders was observed in the native SVGs.

## Passive sensor filter

### Native loading

KiCad 10.0.8 loaded the standalone A4 schematic and exported one native SVG.

### ERC

The native ERC reports **7 violations: 1 error and 6 warnings**.

| severity | type | count |
| --- | --- | ---: |
| error | `power_pin_not_driven` | 1 |
| warning | `lib_symbol_mismatch` | 6 |

The error is the `GND` power input. The fixture is a passive attenuator with no power source, so no power-output pin drives GND. This is an intentional standalone-fixture condition, but it is still a native ERC failure. A `PWR_FLAG` on GND or a documented fixture exception is recommended; the warning must not be hidden.

### Netlist parity

Native XML netlist parity **passes**: 3 expected partitions, 3 actual partitions, no missing or extra partitions. The mirrored input connector and the eight intentional no-connects are represented correctly.

### Native rendering

Native SVG is in `sensor-filter/svg/`; the repository preview is in `sensor-filter/repo-svg/`.

- The mirrored J2 connector is rendered with its pins facing the divider, as intended.
- Symbol geometry, wire connections, junctions, no-connect markers and reference/value positions match the authored topology.
- The native A4 page is mostly empty because the circuit occupies a small area in the upper-left. The repository preview is cropped and larger. This is a page-scale readability limitation, not an electrical failure.
- No clipping or missing symbols were observed.

## Scene warning classification

The scene reports **30 warnings**: 20 `SCH-WIRE-DANGLING`, 7 `SCH-TEXT-TEXT` and 3 `SCH-TEXT-GRAPHIC`.

| class | count | interpretation |
| --- | ---: | --- |
| Scene false positive | 20 | The dangling-wire warnings persist on the angle-corrected copy where native ERC has no unconnected wire endpoints and native netlist parity is 54/54. The scene does not model the sheet-pin angle. |
| Visual readability defect | 10 | The seven text overlaps and three block-border crossings are visible in the native render. Native ERC does not check them. |

The scene did not detect the actual root sheet-pin angle defect: its lint reported zero errors for the original file. The 20 dangling-wire observations are therefore not evidence of the root failure; they are a separate scene geometry interpretation issue. The native-only warnings are classified as follows:

- `lib_symbol_mismatch`: expected for embedded legacy definitions and presentation overrides, not an electrical defect.
- `footprint_link_issues` for SW1: native library resolution defect.
- `power_pin_not_driven` for U3.VI and U2.UVCC: genuine power-input drive issue after the angle fix.
- `power_pin_not_driven` for sensor GND: intentional standalone fixture condition, still an ERC failure.
- `isolated_pin_label` and `unconnected_wire_endpoint`: disappear when the sheet-pin angle is corrected; they are consequences of the root serialization defect.

The full annotated list is in `uno/scene-warnings.json`.

## Remaining defects and recommended actions

1. Serialize right-edge hierarchical sheet pins with angle 0 and left-edge pins with 180. Regenerate the Uno root and rerun native ERC and netlist parity.
2. Add `PWR_FLAG` or an appropriate power-output treatment to `VIN` and `USBVCC`; rerun native ERC.
3. Use a stock `Button_Switch_SMD` footprint or vendor the exact `SW1` footprint with provenance.
4. Decide whether the embedded legacy symbol mismatches are acceptable or regenerate the symbols against the installed libraries.
5. Fix the seven text overlaps and three block-border crossings before visual acceptance.
6. For the sensor fixture, add a `PWR_FLAG` on GND or document a fixture-level ERC exception without suppressing the finding.
7. Keep the scene warning classification and the angle diagnostic in the regression evidence; add a native acceptance gate that catches sheet-pin orientation.

## Evidence layout

```text
experiments/native-schematic-acceptance/
  README.md
  report.json
  uno/
    acceptance.json
    erc.json
    native-netlist.xml
    scene-warnings.json
    diagnostics/sheet-pin-angle-test.json
    logs/
    svg/                    native KiCad exports
    repo-svg/               repository preview exports
  sensor-filter/
    acceptance.json
    erc.json
    native-netlist.xml
    logs/
    svg/                    native KiCad export
    repo-svg/               repository preview export
```

The angle-corrected schematic itself is a temporary diagnostic copy under `outputs/uno-angle-test` and is not committed. The source schematics and authoring code are unchanged by this validation.
