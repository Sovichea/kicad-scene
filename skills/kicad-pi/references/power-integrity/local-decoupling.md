# Local decoupling

## Engineering practice
Minimize mounting loop from actual supply pin through capacitor to reference/return; avoid shared inductive necks.

## Inspection and acceptance
Inspect pad-level path, vias and filled copper; model ESR/ESL/mounting inductance. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Capacitor body distance does not determine loop impedance. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI MT-101 decoupling](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
