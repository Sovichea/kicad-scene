# Gpio

## Engineering practice
Check actual edge rate, load capacitance, domain thresholds, direction and reset state. For long or fast GPIO, evaluate source damping and return.

## Inspection and acceptance
Simulate/measure receiver voltage and timing with actual output model; inspect reference. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Slow toggle rate does not imply slow edges. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
