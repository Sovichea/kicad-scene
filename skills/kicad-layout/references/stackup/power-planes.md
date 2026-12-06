# Power planes

## Engineering practice
Design supply copper for resistance, dynamic impedance and thermal capacity. Prefer [explicit power polygons](../routing/power-polygons.md) for long power paths; a dedicated power plane must be justified against reference-plane and PDN needs. Intentional necks are allowed when qualified; unintended constrictions must be reviewed.

## Inspection and acceptance
Evaluate DC drop and PDN including vias and actual load pins. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
A large plane does not replace local bypass. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [F](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
