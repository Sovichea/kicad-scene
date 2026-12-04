# Compact 915 MHz breadboard radio candidate

A distinct compact revision of the public BRD4270B-inspired demo. The original native demo remains a regression baseline. This revision uses a single electrical intent, actual catalog definitions, local compiled symbols for missing components, the Sheet and Board authoring APIs, the shared SVG renderer, bounded production routing and independent geometry audit. A native project can be exported after routing and filling.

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

## Reproduce

```sh
python -m pip install -e . numpy 'shapely>=2,<3'
kicad-scene library build --symbols demo/brd4270b/compact/library/symbols --footprints demo/brd4270b/compact/library/footprints --output outputs/radio-local --source-version compact-radio-local
python -m pip install -e ".[routing]"
node demo/brd4270b/compact/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/radio-local/api/v1 outputs/radio
kicad-scene route outputs/radio/board.json --intent outputs/radio/routing-intent.json `
  -o outputs/radio/routed.json --report outputs/radio/routing-report.json `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --fill
node demo/brd4270b/compact/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/radio-local/api/v1 outputs/radio render
```

The report preserves blocked branches and geometry findings. No partial route may be called accepted. All outputs are SVG and structured JSON, not native board files.
