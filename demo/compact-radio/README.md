# Compact 915 MHz breadboard radio

## Generate this project

From the repository root, run `kicad-scene generate all demo/compact-radio` to
build the native project and quick offline review. Add `--full` for native
KiCad renders and the full preview, or `--pdn` when DC PDN results are needed.
Run `project`, `render`, `pdn` or `preview` after the command to select one
stage. Outputs are under this demo's `build/` directory. See the
[shared generation workflow](../README.md) for dependencies, offline catalog
selection and retry behavior. The original commands below are retained for
maintainer and historical reproduction.

Install the [KiCad 3D model libraries](https://www.kicad.org/libraries/download/)
for the native 3D render. The generator restores the model references from
the footprint library and includes a project-local balun model. The SMA
and QFN use stock visual stand-ins for the connector and package bodies.
The balun model follows the manufacturer package dimensions.
[Johanson mechanical drawing](https://www.johansontechnology.com/docs/4422/Balun-0900BL15C0050001E.pdf#page=2).


A compact 915 MHz FSK radio inspired by the public BRD4270B reference. The source contains the electrical intent, pinned component definitions, placement, and copper geometry needed to regenerate the native project.

## Design source

The 21.4 × 53 mm board has 56 footprints, 416 track
segments, 104 vias and eight zone outlines. The schematic is
composed explicitly by `source/generate-schematic.mjs` using the authoring API.
`source/layout-source/placement.json` records actual positions, angles, sides,
fields, hierarchical paths and pad-net assignments. Reusable local footprint
geometry in `source/layout-source/footprints/` preserves the land patterns,
including the underside header variant and mask/silkscreen changes.
`source/layout-source/copper.json` records explicit track, via and zone
geometry; `source/generate-pcb.py` materializes it without a prior native PCB or
archive. It does not run an autorouter or claim to reproduce its decisions.

The local library contains custom input symbols/footprints and a minimal
recovered subset of the KiCad 10.0.8 library definitions needed by the
schematic. The stock flash definition is recovered by reversing the known
presentation-only modification of the cached symbol. All seven schematic
S-expressions regenerate identically. The source-only PCB has an exact
canonical match to the authored geometry, except derived fills and board object
UUIDs. No native project snapshots are needed as build inputs.

## Design constraints

- 21.4 × 53 mm, four copper layers, top SMA and bottom USB Micro-B power-only connector.
- Two underside 12-pin headers, 2.54 mm pitch, 17.78 mm row spacing (seven grid intervals). A standard five-terminal-per-side breadboard leaves two usable holes outward from each header contact when centered across the trench.
- 0201 only on the RF matching network; other R/C/L/ferrite footprints 0402. Crystals, connectors, ICs and the ceramic balun retain their actual package sizes.
- 3.3 V direct-supply configuration, integrated DCDC disabled, VREGSW unconnected. USB supplies 5 V to AP2112K-3.3; VMCU header is an output, not a second supply input. No reverse-current protection is claimed. GPIO, reset and SWD exposed. SPI flash upgraded to MX25R3235F SOIC.
- RF topology follows A05, using Johanson 0900BL15C050 alternate with grounded bias and NC terminal left open. All RF and clock routing attempts are constrained to F.Cu. RF part values are starting values, not a validated RF BOM.

## Sources and limitations

- https://www.silabs.com/documents/public/schematic-files/BRD4270B-A05-schematic.pdf (sheets 2 and 4, RF path and signal mapping)
- https://www.silabs.com/documents/public/data-sheets/efr32fg25-datasheet.pdf (direct supply, QFN56, RF matching)
- https://www.johansontechnology.com/docs/2141/0900BL15C050_1zo6B2j.pdf (0805 balun, terminal and mounting geometry)
- https://www.silabs.com/documents/public/application-notes/an928.2-efr32-series2-layout-design-guide.pdf (RF layout guidance)

The compact radio uses manufacturer reference circuits as its electrical design basis. The local Compact library supplies the exact MCU and balun definitions. MCU pad 57 represents the manufacturer's exposed VSS pad 0. The balun land pattern follows the manufacturer drawing. See the [EFR32FG25 engineering record](../../skills/kicad-engineering/references/knowledge/efr32fg25-fsk-radio.md) for the design rationale and verification evidence.

## Manufacturing configuration

The PCB uses JLCPCB `fr4-4l-o1-i0.5-standard-color-routed` and physical stackup
`JLC04161H-1080A`: four layers, nominal 1.6 mm FR4, 1 oz outer copper and
0.5 oz inner copper. The normalized physical sum is 1.54716 mm, including
the catalog copper and mask conventions. The built-in subset derives
from public JLCPCB data; `--dataset` accepts the full local normalized
archive. A profile is not a confirmed order or assembly quote.

The placement has locked mechanical anchors. Final routing uses 0.15 mm minimum width, 0.50 mm vias with 0.20 mm drills, and distinct supply and RF widths. The 0.27 mm antenna feed estimate does not qualify matching networks, launches, solder mask or controlled impedance.

## Author and verify the design

From the repository root, install the Python dependencies with
`pip install -e ".[dev]"` and use Node 22 or newer. Build into a new directory.

```sh
python tools/build_demo.py compact-radio --output outputs/radio
```

Open `outputs/radio/export/project/radio.kicad_pro`. The build compiles the
pinned and local libraries, generates all seven schematic sheets, reproduces
and checks the PCB geometry and project rules, fills the planes,
and runs strict standalone ERC, parity, and DRC.

To check the generated files independently with KiCad 10:

```sh
kicad-cli sch erc --exit-code-violations outputs/radio/export/project/radio.kicad_sch
kicad-cli pcb drc --schematic-parity --exit-code-violations outputs/radio/export/project/radio.kicad_pcb
```


## PNG previews

Open the [schematic](export/render/schematic.png), its
[six functional sheets](export/render/schematic-sheets/), or the
[PCB preview](export/render/pcb-top-3d.png).
To reproduce the PNGs in `build/render/` with KiCad 10 and a rasterizer:

```sh
kicad-scene generate all demo/compact-radio --full
```
