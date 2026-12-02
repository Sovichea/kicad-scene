# PCB STEP and mechanical datums

## Engineering practice

Export the actual populated KiCad board, record board thickness, side, units, origin and transform into enclosure coordinates. Anchor stable datums at mounting holes/outline and check connector positions on both sides. Track PCB revision and DNP variant.

## Inspection and acceptance

Compare at least three non-collinear landmarks, board thickness, connector mating direction and model coverage against native board. Missing models require documented conservative envelopes or an open check.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

STEP visual fit does not prove all components were exported; mirrored axes and bottom-side rotation require explicit checks. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [KiCad PCB editor, mechanical model export](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [build123d STEP import/export](https://build123d.readthedocs.io/en/latest/how_to/import_export.html)
