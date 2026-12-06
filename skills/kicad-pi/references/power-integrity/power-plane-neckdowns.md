# Power plane neckdowns

## Engineering practice
Plan current paths to loads using [intentional power copper geometry](../../../kicad-layout/references/routing/power-polygons.md). Prefer an adequate and reasonably consistent conducting cross-section along open current paths. Narrow sections at vias, thermal spokes, cuts and power polygons may be necessary; do not create them by default. Identify the engineering reason for each significant constriction and remove avoidable necks even if electrical limits pass. Retain necessary constrictions when electrically and thermally qualified, regardless of appearance. Unverified necessary constrictions remain pending.

## Inspection and acceptance
Inspect the actual filled cross-section relative to adjacent regions, source/load paths and nearby obstacles or reserved corridors. Distinguish authored pinches from clearance-generated necks. If a neck has no identifiable purpose, trial a simpler legal boundary and recheck. Extract DC resistance/current distribution, evaluate dynamic impedance. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Wide average plane area can conceal narrow bottlenecks. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI MT-101 decoupling](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
