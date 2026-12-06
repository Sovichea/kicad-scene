# Pdn validation

## Engineering practice
Use DC IR-drop, AC impedance and load-step simulations with geometry-derived parasitics and actual load/regulator behavior as applicable. Model the actual conducting polygons/fills, pads, via barrels, layer transitions and return path. Include deliberate necks and expansions; evaluate current crowding and shared loads. Record source/load scenarios, material/temperature, boundary conditions, convergence, acceptance limits and results. Missing required analysis remains pending, not a geometric pass.

## Inspection and acceptance
Check convergence, tolerance and bench measurement where required; record evidence and assumptions. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Geometric proxies are not direct impedance or transient measurements. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI MT-101 decoupling](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
