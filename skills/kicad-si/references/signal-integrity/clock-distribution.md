# Clock distribution

## Engineering practice
Identify fanout, jitter, edge rate, impedance and termination; place clock source/fanout and keep return consistent, isolate noisy switching regions.

## Inspection and acceptance
Verify skew/jitter/overshoot and receiver timing; inspect routing branches and terminations. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Clock frequency alone understates high-frequency content. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [KiCad PCB editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
