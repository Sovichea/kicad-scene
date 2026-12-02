# Loss budget

## Engineering practice
Allocate channel insertion and return loss, connector, via, package and crosstalk budget over relevant frequency range. Select materials and route topology accordingly.

## Inspection and acceptance
Cascade compatible S-parameters with correct reference impedance and use link/eye analysis. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not sum dB budgets blindly when multiple reflections matter. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [KiCad PCB editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
