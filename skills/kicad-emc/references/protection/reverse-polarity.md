# Reverse polarity

## Engineering practice
Trace reverse supply, body diode, gate stress and backfeed paths; select protection appropriate to current, voltage and losses.

## Inspection and acceptance
Simulate/check worst reverse and normal conditions, startup and thermal behavior. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
A series diode can cause unacceptable drop; MOSFET orientation matters. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [TI SLVA680A ESD layout](https://www.ti.com/lit/an/slva680a/slva680a.pdf)
- [TI isolation design resources](https://www.ti.com/isolation/overview.html)
- [KiCad PCB Editor documentation](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
