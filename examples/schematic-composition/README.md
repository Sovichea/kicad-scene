# Multi-sheet composition acceptance example

A small catalog-backed signal chain exercises a native root and three distinct
functional child sheets, explicit parent/child port mappings, both root pin
sides, actual root signal wires, directional ports, global GND without root
ports, a mirrored connector, facing-pin placement, automatic field placement,
measured-text collision review and fitted functional frames. It is a tool
qualification fixture, not a proposed product or validated electrical design.

Run from an installed project with its local kit and a configured component
catalog (use `KICAD_SCENE_LIBRARY_CATALOG` for an offline package):

```sh
node .kicad-scene/examples/schematic-composition/multi-sheet.mjs outputs/hierarchy-example
kicad-scene erc outputs/hierarchy-example/multi-sheet.kicad_pro --strict
kicad-scene lint outputs/hierarchy-example/multi-sheet.kicad_pro --strict --format json
kicad-scene schematic-audit outputs/hierarchy-example/multi-sheet.kicad_pro --references outputs/hierarchy-example/schematic-references.json -o outputs/hierarchy-example/schematic-audit.json
```

From a framework checkout, omit the `.kicad-scene/` prefix. Choose a new output
folder for each run. The example never overwrites existing files. Inspect the
root and child files and the actual generated SVGs in `render/`. Review
`composition-report.json` for all child checks and root/port records.

Acceptance: four native sheets, 16 physical component pins (excluding power
markers), eight intentional NCs, four electrical partitions and four root
signal ports. Root net labels are naming annotations on continuous wires;
removing them must not break electrical partitions. Global GND must remain
connected across children and have a justified power driver. Independent strict standalone
ERC must be clean and native-file lint must report no findings. Each child
must have a `clear-estimate` readability report. The CI test checks these
and verifies failures for incorrect mappings, inward exits, occupied geometry
and missing connections. The separate existing Uno regression exercises a
root plus four child sheets with 213 physical pins and 54 net partitions.

Scope: one-level distinct child files. The existing JS verifier rejects
nested/repeated child files. Python ERC covers repeated native instances;
this is not a claim that the new JS composer generates those cases. The root
uses real orthogonal signal interconnects with one parent-local net label per
connected net. Field placement, bounds
and crop are geometric assistance, not a replacement for native plot review.

The generated reference record is fixture-only, not external manufacturer evidence. The independent native audit must pass in CI.
