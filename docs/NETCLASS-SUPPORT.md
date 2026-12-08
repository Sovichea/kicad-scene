# Native net class integration

The engine now implements initial native schematic net class authoring and
standalone membership resolution. Targeted KiCad 10.0.8 native schematic and
PCB interoperability fixtures have been verified; broader coverage remains needed.

## Implemented

- `Sheet.ruleArea({bounds, netClass, expected, at})` emits a native rectangular
  rule area and directive. Bounds and anchor use the sheet coordinate grid.
  `expected` lists the distinct intended nets; mismatches fail validation.
- `Sheet.netClassDirective(net, at, netClass)` assigns a class at a verified
  wire/pin location. Both APIs accept a class name or array of class names.
- Supply `netClasses` and optional `netClassPatterns` to project file generation.
  The Default class must explicitly supply approved `track_width`, `clearance`,
  `via_diameter`, and `via_drill` in mm. Schematic widths are in mils. Undefined
  properties inherit from lower-priority classes and Default.
- The standalone connectivity engine resolves rule-area and directive membership
  from native schematic geometry; netlist export includes `netclasses`.
- When schematic and PCB are available together, resolve classes against exact
  physical reference/pin partitions, not guessed net-name aliases.
- Constraint bundles expose effective nominal routing properties separately
  from hard manufacturing minima. Explicit local route geometry overrides
  class defaults but must still obey hard limits.

## Remaining validation and scope

Native export now preserves source project class definitions, assignments,
patterns and drawing settings. A portable routed constraint context is
retained; incompatible class policies or lost custom rules fail closed.
A KiCad 10.0.8 fixture using two actual three-pin header footprints and
three routed signals produced zero native DRC errors and no unconnected
items. A deliberate 0.30 mm clearance against a 0.40 mm aggregate class
was detected by native DRC. The fixture validates this scoped PCB case,
not full schematic/PCB parity or all class matching features. The standalone schematic scene renderer does not yet
draw all native rule-area/directive graphics; the authoring SVG does.
Pattern matching currently uses glob-style matching; custom KiCad matcher
and composite-class conditions need further parity tests. Differential
properties are exposed but automatic differential routing from class
membership alone is not implemented. Native export and roundtrip persistence
must be tested with real projects, including unnamed nets, buses, hierarchical
instances, overlapping classes and independent routing groups.

Do not treat the standalone regressions as proof of native interoperability.
