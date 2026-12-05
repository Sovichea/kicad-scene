# PCB mounting and supports

## Engineering practice

Define mounting-hole centers, diameter/type and locating pattern manually
in the approved PCB/enclosure coordinate system before PCB automatic
placement or routing. Preserve the approved pattern through PCB
optimization; changes require coordinated mechanical approval and
re-verification. See the [PCB mechanical placement gate](../../../kicad-layout/references/placement/mechanical.md).
Choose fixed and floating locating features where required to accommodate tolerance and expansion. Provide standoff contact only at allowed regions, underside clearance, screw head/tool space and electrical isolation. Avoid imposing bending through non-coplanar bosses.

## Inspection and acceptance

Check hole diameters, center distances, PCB edge, underside parts, support coplanarity, fastener swept volumes and board deflection under connector loads.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

Do not rely on connector solder joints as structural fasteners unless rated; do not force misaligned mounting holes. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [KiCad PCB editor, mechanical model export](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [build123d CAD documentation](https://build123d.readthedocs.io/en/latest/)
