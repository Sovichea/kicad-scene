# Terminations

## Engineering practice
Choose series source, parallel load, Thevenin, AC or specified termination according to topology and loading. Place termination at electrical endpoint, not merely nearby component body.

## Inspection and acceptance
Model driver, line, branches and resistor parasitics; measure overshoot and settling at receiver. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
A matched load may consume DC power; not every bus is point-to-point. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [KiCad PCB editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
