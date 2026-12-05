# Compact 915 MHz breadboard radio candidate

A compact 915 MHz radio candidate inspired by the public BRD4270B reference. This revision uses a single electrical intent, actual catalog definitions, local compiled symbols for missing components, the Sheet and Board authoring APIs, the shared SVG renderer, bounded production routing and independent geometry audit. A native project can be exported after routing and filling.

## Current schematic redesign (M2 candidate)

The reference-based 915 MHz FSK-only redesign uses the reviewed hierarchical
schematic generator [generate-schematic.mjs](generate-schematic.mjs),
with [M1-INTENT.json](M1-INTENT.json) as its component and pin/net inventory.
See [M2-REVIEW.json](M2-REVIEW.json) for the tested source and native sheet
digests, standalone and KiCad 10.0.8 ERC results, and native netlist
comparison. The candidate awaits explicit human M2 approval. No placement
or routing has been authorized or changed for this candidate.

Run with the same compatible checkout, pinned catalog and compiled local
Compact library:

```sh
node demo/compact-radio/generate-schematic.mjs <pinned-catalog-directory> <compiled-local-catalog-api/v1> <new-output-directory>
```

The generator creates the five-unit MCU definition from the baseline
Compact:EFR32FG25 symbol, preserving its verified pin identities and
displaying the selected SPI, SWD and oscillator functions. It writes the
native hierarchical schematic, scene previews and composition report
without generating board geometry. For native ERC resolve the exact
footprints and symbol libraries in the output, as in the locally tested
review package. The existing board generator and checked-in export below
remain historical candidates; do not use them as evidence of M2 approval
or publish them as the new redesign.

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

The public catalog lacks the exact MCU and balun symbols. Local source library definitions are compiled with the existing compiler; the original public demo MCU pin numbering uses 57 for the exposed pad (manufacturer VSS pad 0). The balun candidate land pattern is derived from the manufacturer drawing, not the old SOT-363 substitution. Confirm land pattern orientation and RF BOM, LDO thermal behavior, 0402 capacitor effective capacitance, clock loading, firmware supply configuration, stackup, impedance, return paths, EMC, and regulatory compliance before fabrication. No native ERC/DRC or RF validation claimed.

## Manufacturing configuration

All PCB candidates select JLCPCB `fr4-4l-o1-i0.5-standard-color-routed` and physical stackup
`JLC04161H-1080A`: four layers, nominal 1.6 mm FR4, 1 oz outer copper and
0.5 oz inner copper. The normalized physical sum is 1.54716 mm, including
the catalog copper and mask conventions. The built-in subset derives
from public JLCPCB data; `--dataset` accepts the full local normalized
archive. A profile is not a confirmed order or assembly quote.

The generator writes `board.json`, `fabrication.json` and PCB previews.
Mechanical positions are explicitly authored and locked reference-design
proposals, not user-approved enclosure fits. Routing, fill, native export
and strict verification must pass on the exact generated candidate.

The routing intent uses a 0.12 mm dense-signal/local RF width, distinct
supply and ground widths, and a stackup-derived preliminary 50-ohm
microstrip width for ANT. The formula does not qualify matching networks,
launches, solder mask or final controlled impedance.

## Reproduce

```sh
python -m pip install -e ".[routing,dev]"
python tools/build_demo.py compact-radio --output outputs/radio
```

Previous geometry-only closure is recorded in the historical
[CI artifact](https://github.com/Sovichea/kicad-scene/actions/runs/47072704797).
Re-run the revised manufacturing and width policy before making new
connectivity, RF or fabrication claims.

## Checked-in export

See [export/](export/). Generate and publish a complete verified package:

```sh
python tools/build_demo.py compact-radio --output outputs/compact-radio --publish
```

Requires KiCad 10 for native ERC/DRC/parity and Gerber, drill, BOM and
placement export. If verification fails, the previous checked-in export
is preserved; inspect the candidate in the output directory.
