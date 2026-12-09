# Component selection and catalog discovery

Use the exact MPN, datasheet, electrical pin functions and package land
pattern. A matching library name is not proof of electrical compatibility.

For new designs, first complete the
[reference-first research workflow](../../kicad-schematic/references/architecture/reference-designs.md)
before selecting components. Once the architecture is understood, start exact
component lookup with the public CLI instead of scanning `.kicad_sym` or `.kicad_mod` files:

```sh
kicad-scene catalog library search STM32F103 --kind symbol --limit 5
kicad-scene catalog library symbol Device:R
kicad-scene catalog library footprint Resistor_SMD:R_0603_1608Metric
kicad-scene catalog library pair Device:R Resistor_SMD:R_0603_1608Metric
```

See `.kicad-scene/CATALOGS.md` for defaults, offline configuration, and exact
lookup/authoring APIs. Use raw native libraries only for unsupported or custom
parts after catalog lookup; imported native projects retain their definitions.
The public pinned KiCad 10.0.8 catalog is
https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ .
Access is optional and must be verified; local catalog roots also work.

To compile a local library:
```sh
kicad-scene library build --symbols /path/to/symbols --footprints /path/to/footprints --output outputs/catalog --source-version local-pinned
kicad-scene library verify outputs/catalog
```
Use the local kit's documented `openLibraryCatalog` and `searchLibrary`
from `packages/authoring/catalog-access.mjs` for programmatic retrieval.
Search the metadata index with small paginated queries, shortlist IDs, then
retrieve selected symbol/footprint objects and check hashes and pin-pad
mapping. The catalog pair operation checks numbered pad parity, not device
suitability. Do not dump the full index or geometry into context. Preserve
source/version/hash, local overrides and complete native definitions.

For custom components, use the exact datasheet and package drawing, create
project-local native definitions and compile/verify them. Check multi-unit
pins, electrical types, mechanical and thermal pads, mask/paste and package
orientation. Respect upstream licenses and project-local library attribution.
Read the [library specialist](../../kicad-library/SKILL.md) for domain guidance.
