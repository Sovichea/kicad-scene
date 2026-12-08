# Layer planning

## Engineering practice
Propose and obtain human approval of the layer count, layer roles, routing permissions and physical stackup under the [project PCB technology baseline](../../../kicad-scene/references/pcb-baseline.md). Choose layers from escape, reference, power, impedance and manufacturing needs; assign reference per signal layer. Apply the established four-layer policy where selected: equal F.Cu/B.Cu base costs, protected In1.Cu ground reference, penalized In2.Cu. Prefer a continuous ground reference for each outer signal layer; a second ground plane is supported. Do not allocate In2.Cu to a supply by default merely to simplify power routing. Justify any different plane allocation and obtain project-specific authorization for changed layer permissions.

## Inspection and acceptance
Inspect actual stackup and critical net routes. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Four layers alone do not guarantee SI. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [F](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
