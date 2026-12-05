# Compact 915 MHz breadboard radio candidate

A compact 915 MHz radio candidate inspired by the public BRD4270B reference. This revision uses a single electrical intent, actual catalog definitions, local compiled symbols for missing components, the Sheet and Board authoring APIs, the shared SVG renderer, bounded production routing and independent geometry audit. A native project can be exported after routing and filling.

## Reviewed source-only design

The final reviewed 21.4 × 53 mm candidate has 56 footprints, 401 track
segments, 88 through vias and two inner-plane outlines. The schematic is
composed explicitly by `generate-schematic.mjs` using the authoring API.
`layout-source/placement.json` records actual positions, angles, sides,
fields, hierarchical paths and pad-net assignments. Reusable local footprint
geometry in `layout-source/footprints/` preserves the reviewed land patterns,
including the underside header variant and mask/silkscreen changes.
`layout-source/copper.json` records explicit reviewed track, via and zone
geometry; `author-layout.py` materializes it without a prior native PCB or
archive. It does not run an autorouter or claim to reproduce its decisions.

The local library contains custom input symbols/footprints and a minimal
recovered subset of the KiCad 10.0.8 library definitions needed by the
schematic. The stock flash definition is recovered by reversing the known
presentation-only modification of the cached symbol. All seven schematic
S-expressions regenerate identically. The source-only PCB has an exact
canonical match to reviewed geometry, except derived fills and board object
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

The compact radio uses manufacturer reference circuits as its electrical design basis. The local Compact library supplies the exact MCU and balun definitions. MCU pad 57 represents the manufacturer's exposed VSS pad 0. The balun land pattern follows the manufacturer drawing. See the [M2 review](review-m2/REVIEW.md) for the native schematic verification results.

## Manufacturing configuration

All PCB candidates select JLCPCB `fr4-4l-o1-i0.5-standard-color-routed` and physical stackup
`JLC04161H-1080A`: four layers, nominal 1.6 mm FR4, 1 oz outer copper and
0.5 oz inner copper. The normalized physical sum is 1.54716 mm, including
the catalog copper and mask conventions. The built-in subset derives
from public JLCPCB data; `--dataset` accepts the full local normalized
archive. A profile is not a confirmed order or assembly quote.

The reviewed placement has locked mechanical anchors. Final routing uses 0.15 mm minimum width, 0.50 mm vias with 0.20 mm drills, and distinct supply and RF widths. The 0.27 mm antenna feed estimate does not qualify matching networks, launches, solder mask or controlled impedance.

## Author and verify the design

From the repository root (Python dependencies installed with `pip install -e
".[dev]"`, Node 22 or newer), use a fresh output directory. Each command is
an explicit stage, rather than a generic demo builder.

```sh
kicad-scene library build --symbols demo/compact-radio/library/pinned/symbols --footprints demo/compact-radio/library/pinned/footprints --output outputs/radio-pinned --source-version compact-radio-pinned
kicad-scene library build --symbols demo/compact-radio/library/symbols --footprints demo/compact-radio/library/footprints --output outputs/radio-local --source-version compact-radio-local
node demo/compact-radio/generate-schematic.mjs outputs/radio-pinned/api/v1 outputs/radio-local/api/v1 outputs/radio
python demo/compact-radio/author-layout.py outputs/radio
python demo/compact-radio/verify-authored-layout.py outputs/radio
kicad-scene erc outputs/radio/radio.kicad_pro --strict
kicad-scene parity outputs/radio/radio.kicad_pro --strict
kicad-scene drc outputs/radio/radio.kicad_pro --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A --refill-zones --strict
```

Regenerate native zone fills and independently validate with KiCad 10.0.8:

```sh
kicad-cli sch erc --exit-code-violations outputs/radio/radio.kicad_sch
kicad-cli pcb drc --refill-zones --save-board --schematic-parity --exit-code-violations outputs/radio/radio.kicad_pcb
```

The prior reviewed native board passed DRC with zero unconnected items and
zero parity issues. The regenerated design has passed standalone ERC, parity
and manufacturer-aware DRC with an in-memory refill, but native KiCad
verification of the regenerated files remains pending. Native fills are not
committed. RF/EM, reference return, thermal/assembly and manufacturing
qualification remain separate engineering work.
