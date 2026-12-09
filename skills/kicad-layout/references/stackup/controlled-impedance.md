# Controlled impedance

## Engineering practice
Before routing, determine layer-dependent width/gap from actual cross-section,
mask, copper and reference geometry. Record target impedance and tolerance,
line type (microstrip, grounded coplanar, stripline or coupled structure as
applicable), actual stackup inputs and calculation/synthesis result. For
differential signals solve the coupled structure. Use the result to reserve
placement corridors and set per-net/group constraints. Recheck actual
routed geometry after fill. See [mandatory physical layout policy](../routing/physical-acceptance.md).

## Inspection and acceptance
Compare field solver/fab results and native constraints; validate as-built coupon if needed. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Width alone cannot establish impedance. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [F](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
