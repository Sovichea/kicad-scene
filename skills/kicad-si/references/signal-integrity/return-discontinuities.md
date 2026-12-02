# Return discontinuities

## Engineering practice
Trace reference copper below every segment and around split, cutout, connector and antipad field; design return transfer when reference changes.

## Inspection and acceptance
Inspect actual filled copper; use EM or appropriate TDR model for discontinuities. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Same GND label does not guarantee a low-inductance path. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [KiCad PCB editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
