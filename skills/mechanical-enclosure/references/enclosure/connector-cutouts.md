# Connector apertures and mating clearance

## Engineering practice

Manually establish connector positions and orientations against the
approved panel/board datums before PCB automatic placement or routing.
Align actual mating or wire-entry faces, not footprint origins. Freeze
the approved connector interface; a change in pose or body projection
requires coordinated mechanical approval. See the
[PCB mechanical placement gate](../../../kicad-layout/references/placement/mechanical.md).
Use exact connector mating envelope and tolerance, body projection, plug overmold and insertion/removal direction. Include panel thickness, chamfer and cable bend space; avoid transmitting repeated insertion force into unsupported PCB.

## Inspection and acceptance

Check swept plug and cable envelopes, cutout offset against PCB tolerance and actual sample fit; simulate support deflection if relevant.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

Nominal connector body size is not plug/access clearance. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [KiCad PCB editor, mechanical model export](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [build123d STEP import/export](https://build123d.readthedocs.io/en/latest/how_to/import_export.html)
