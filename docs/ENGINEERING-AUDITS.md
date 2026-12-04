
# Engineering acceptance audits

The IEC-01 held-out benchmark exposed a 64-pin MCU package mismatch and
unclosed / mismatched Ethernet paths. Pin-number parity is necessary but
does not establish mechanical compatibility. These new tools are read-only,
return JSON and distinguish fail (exit 1) from incomplete (exit 3) and
supported checks passing (exit 0).

## Package check

```sh
kicad-scene package-check project.kicad_pcb --procurement procurement.csv -o package-audit.json
```

The per-reference CSV requires `Reference,Package,Footprint,LCSC Part Number`;
optional `Pitch mm` supplies a datasheet-verified pitch. A pitch present in the
supplier package string is also accepted. The tool compares declared QFP
family, nominal body dimensions, actual numbered pad count and measured
four-row pad pitch against the explicit supplier evidence. It recognizes
QFP, LQFP and TQFP names, including IEC-01's
`LQFP-64(10x10)` vs `Package_QFP:LQFP-64_7x7mm_P0.4mm`.
The latter must fail even though both have 64 pins.

Unrecognized package families and missing pitch evidence are incomplete,
not passes. The report lists PCB references omitted from the CSV; inspect
these for DNP, mounting holes, fiducials and missing procurement rows.
This is not a live supplier lookup, a complete datasheet/land-pattern audit,
or a pin-1, assembly orientation or package tolerance certification.

## Pair audit

```sh
kicad-scene pair-audit routed.json --intent pairs.json -o pair-audit.json
```

Example intent (use exact physical pad IDs from the board):

```json
{
  "schema": "pcb-pair-audit/1",
  "pairs": [{
    "name": "USB", "layer": "F.Cu",
    "positive": [{"net": "USB_DP", "from": "J5:B6:0", "to": "U1:44:0"}],
    "negative": [{"net": "USB_DM", "from": "J5:B7:0", "to": "U1:43:0"}],
    "max_skew_mm": 0.5,
    "min_spacing_mm": 0.15,
    "min_width_mm": 0.15,
    "max_width_mm": 0.16,
    "reference": {"net": "GND", "layer": "In1.Cu", "max_uncovered_mm": 0.5}
  }]
}
```

Each side can declare multiple sections, such as Ethernet RX through series
components. Explicit section endpoints must identify real pad records on the
declared net/layer. The analyzer measures shortest connected centerline paths,
minimum track copper-to-copper spacing, track widths, off-layer tracks, vias
and optional uncovered centerline length over stored/generated ground fill.
A missing centerline path fails; missing requested reference-plane fill is
incomplete. Reference projection includes stubs and connector antipads; choose
a justified tolerance. Missing impedance or coupled-length verification is
outside this geometric scope. No claim of matched impedance, maximum pair
spacing, waveform quality, or actual board acceptance is made.

The analyzer does not route pairs; use explicit routed geometry and retain
the independent connectivity, native DRC and engineering review gates.
