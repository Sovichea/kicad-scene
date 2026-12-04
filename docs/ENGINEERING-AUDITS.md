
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

The input may also be a `pcb-geometry/1` JSON board before routing. The
check uses each part's actual embedded native footprint definition, rejects
identity mismatches, and reports absent definitions as incomplete. Run it
before placement/routing and again after native export.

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

## Native export: physical construction and hierarchy

```sh
kicad-scene export-native routed.json -o project/board.kicad_pcb --schematic source/root.kicad_sch --project project/board.kicad_pro --manufacturer jlcpcb --dataset jlcpcb-kicad.zip --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A --copper-finish ENIG --rules-file source/board.kicad_dru
```

The selected normalized stackup now serializes physical copper thickness,
each prepreg sublayer (including `addsublayer`), core material, dielectric
thickness and available permittivity/loss data. The archive's current
copper/coating convention is 0.035 mm for 1 oz, 0.0152 mm for 0.5 oz and
0.03048 mm mask allowance per side; these are modeled values, not independent
measurements. The exported general thickness is the physical sum; the JSON
report preserves nominal thickness separately. Unsupported mixed gap types
and inconsistent layer counts are rejected, not approximated.

Relative child-sheet files are discovered recursively and copied with their
relative paths unchanged; missing files, directory escapes, cycles and
conflicting embedded library definitions are rejected. Embedded symbols from
all sheets are collected into project-local libraries. An explicit rules file
can be copied unchanged; this is not automatic conditional-rule synthesis.
Use a fresh output directory and check native ERC/DRC and schematic parity.
The export does not yet reconcile native net aliases, sheet-instance paths,
all footprint properties, or manufacturing files.
