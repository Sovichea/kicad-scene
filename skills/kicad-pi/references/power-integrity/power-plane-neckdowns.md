# Power plane neckdowns

## Engineering practice
Plan current paths to loads using [intentional power copper geometry](../../../kicad-layout/references/routing/power-polygons.md). Narrow sections at vias, thermal spokes, cuts and power polygons may be intentional. Identify and evaluate each significant constriction; reject those that fail electrical/thermal requirements, not those that merely look narrow. Unverified constrictions remain pending.

## Inspection and acceptance
Extract DC resistance/current distribution, evaluate dynamic impedance. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Wide average plane area can conceal narrow bottlenecks. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI MT-101 decoupling](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
