# BRD4270B-inspired demo

A complete small design produced with `kicad-scene`: EFR32FG25 915 MHz radio
board, built as a 4-layer JLCPCB board with 0402 passives, no board-ID EEPROM,
no test points, and a 3D model on every footprint.

The reference is Silicon Labs **BRD4270B-A03**
(EFR32FG25B222F1920IM56, 915 MHz, 14 dBm). This is a functional demo, not a
certified copy of the reference layout.

## What is in the demo

| block | parts |
| --- | --- |
| MCU | U1 EFR32FG25B222F1920IM56, 39.000 MHz crystal, 32.768 kHz crystal |
| Memory | U2 MX25R8035F SPI flash, three pull-ups |
| Radio | U4 0900BL15C050 balun, 915 MHz matching/filter, SMA |
| Power | USB Micro-B, SMF5.0A TVS, TPS79933 3.3 V LDO, bulk and decoupling |
| Debug | 2x05 1.27 mm SWD header, reset pull-up and capacitor |
| Decoupling | 10 × VMCU/GND 0402, 9 × rail 0402, 3 × bulk 0402 |

Every resistor, capacitor and inductor uses a 0402 footprint. The MCU is the
stock `QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm`; the balun uses the stock
`SOT-363_SC-70-6` package, and the SMA and USB connectors are stock edge-mount
footprints. Values and net names follow the reference schematic; the exact RF
matching topology is an approximation (see **Deviations**).

## Board

- 80 × 60 mm, 4 copper layers, 1.6 mm, HASL lead-free.
- JLCPCB-compatible stackup: 1 oz outer copper, 0.5 oz inner copper, 7628
  prepreg, 1.065 mm FR4 core, εr 4.6.
- 61 footprints, 216 pads, 35 connected nets, 463 tracks, 80 vias, 4 zones.
- GND pour on F.Cu, B.Cu and In1.Cu; VMCU pour on In2.Cu; eight stitching
  vias. FreeRouting used F.Cu, In1.Cu, In2.Cu and B.Cu for signals, so the
  inner pours are slotted around those traces rather than solid planes.
- Routing rules: 0.1 mm minimum clearance, 0.2 mm track (0.15 mm minimum),
  0.45/0.2 mm via, 0.2 mm minimum through drill, 0.2 mm hole clearance.
- The SMA overhangs the right edge by design (`PCB-FOOTPRINT-OUTSIDE` info).

## Deviations from BRD4270B-A03

- USB is power-only in this demo: D+/D− are unconnected. The reference uses the
  USB data pair for the board controller.
- The WSTK headers, board-ID EEPROM, test points, 3.6 V regulator and power
  mux are omitted.
- The 915 MHz matching network is built from the reference values/net names,
  but is not a trace-for-trace copy. The balun is the 0900BL15C050 in a
  SOT-363 package substitute.
- The reference board is smaller and uses its own layer stack; this demo uses
  a 80 × 60 mm outline and a generic 4-layer JLC stack to make the review
  geometry readable.
- The USB connector is the stock Molex `USB_Micro-B_Molex_47346-0001`
  footprint because its 3D model is present in the KiCad 10 library. The
  reference uses an Amphenol connector whose 3D model is missing from the
  installed library.

## Files

| file | purpose |
| --- | --- |
| `parts.py` | symbol geometry, MCU pin/net map, component and net table |
| `gen_schematic.py` | writes `brd4270b.kicad_sym`, `.kicad_sch`, `.kicad_pro`, library tables |
| `gen_pcb.py` | writes the placed board, 4-layer stackup, zones, stitching vias, native `.kicad_pcb` |
| `check_parity.py` | compares the schematic netlist with PCB pad nets |
| `brd4270b.kicad_sch` | generated label-driven schematic |
| `brd4270b.kicad_pcb` | generated routed board |

Generated reviews, DSN/SES files and the STEP model stay under `outputs/` and
are ignored by Git.

## Reproduce

```powershell
# schematic (system Python 3.10+)
python demo/brd4270b/gen_schematic.py
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch erc `
    --format json -o demo/brd4270b/outputs/erc.json demo/brd4270b/brd4270b.kicad_sch

# board + autoroute (KiCad's bundled Python has pcbnew)
& "C:/Program Files/KiCad/10.0/bin/python.exe" demo/brd4270b/gen_pcb.py --route --passes 30
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" pcb drc `
    --format json -o demo/brd4270b/outputs/drc.json demo/brd4270b/brd4270b.kicad_pcb

# review without rendering
python -m kicad_scene lint demo/brd4270b/brd4270b.kicad_sch
python -m kicad_scene lint demo/brd4270b/brd4270b.kicad_pcb `
    --clearance 0.1 --copper-edge 0.3 --hole-clearance 0.2 `
    --hole-to-hole 0.2 --min-drill 0.2

# netlist ↔ PCB parity
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch export netlist `
    --format kicadsexpr -o demo/brd4270b/outputs/brd4270b.net demo/brd4270b/brd4270b.kicad_sch
& "C:/Program Files/KiCad/10.0/bin/python.exe" demo/brd4270b/check_parity.py
```

`gen_pcb.py` needs the FreeRouting CLI. Set `FREEROUTING_CLI` to the
`freerouting-cli.exe` path; the default points at a local Temp install. Set
`KICAD_FOOTPRINT_DIR` if KiCad is installed elsewhere.

## Verification

| check | result |
| --- | --- |
| `kicad-cli sch erc` | 0 violations |
| `kicad-cli pcb drc` | 0 violations, 0 unconnected items |
| `kicad-scene lint` schematic | no findings |
| `kicad-scene lint` board (demo rules) | 0 errors/warnings, 2 info (SMA and USB edge-connector overhangs) |
| schematic ↔ PCB parity | 172 connected pins checked, no missing or wrong pads |
| 3D models | 61/61 present; STEP export resolves every model |
| STEP export | `outputs/brd4270b.step`, 3.74 MB |

The board passes DRC at the declared 0.1 mm clearance / 0.2 mm hole rule set.
The tool's out-of-the-box PCB clearance default is larger, so pass the flags
shown above when reviewing this board.

## Token cost

Measured with `kicad-scene tokens`; tokens are `ceil(characters / 4)`.

| surface | schematic | board |
| --- | ---: | ---: |
| index | 43 | 48 |
| findings | 3 | 102 (includes 2 info) |
| report | 351 | 471 |
| scene DSL | 21,003 | 22,571 |
| scene JSON | 105,582 | 154,747 |

The useful review loop is the first two rows: **43–99 tokens per pass**, plus
about 1,000 tokens for a focused `zoom` around a block. The full DSL/JSON
surfaces are diff/cache bases, not context to paste.

### Authoring estimate

The generated files are large, but an agent does not need to read them whole:
it writes the generator and reads the tool's findings and zooms.

| phase | source + artifact | if read whole | practical agent loop |
| --- | ---: | ---: | ---: |
| schematic | 204 KB | ~51k tokens | ~25–35k tokens |
| PCB layout | 641 KB | ~160k tokens | ~30–45k tokens |

The practical estimates include the initial reference notes and part/net table,
one or two ERC/DRC iterations, the routing log and a few focused review zooms.
They assume the agent keeps the generated `.kicad_sch` / `.kicad_pcb` out of
its context and works through `parts.py`, `gen_*.py` and `kicad-scene`.

## Compact breadboard revision

See [compact](compact/README.md) for the new catalog-backed schematic/PCB workflow and current geometry acceptance status. This original native demo remains the reproducible baseline.
