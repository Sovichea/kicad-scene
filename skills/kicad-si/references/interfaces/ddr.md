# Ddr

## Engineering practice
Use exact controller/memory guide for topology, byte lanes, DQS, clocks, CA/control, termination, Vref and training; plan escape before placement.

## Inspection and acceptance
Calculate timing by specified group including package/layer delay, simulate timing corners and verify training. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not match every DDR trace to the same length or reuse another generation's rules. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [TI AM62x DDR layout (device-specific)](https://www.ti.com/lit/an/sprad06c/sprad06c.pdf)
