# Time domain tuning

## Engineering practice
Use propagation delay rather than raw length when stackup differs; group timing relative to specified strobe/clock, keep meanders separated.

## Inspection and acceptance
Check native tuning profiles, modeled delay and timing margin across corners. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Dense serpentine sections may self-couple and reduce effective delay. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [KiCad PCB editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
