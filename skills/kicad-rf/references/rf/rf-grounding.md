# Rf grounding

## Engineering practice
Keep feed reference continuous, low-inductance shunt returns and specified exposed-pad ground; separate noisy current paths.

## Inspection and acceptance
Inspect filled copper, pad/via geometry and grounding of matching parts; evaluate coupling. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
More ground copper/vias can harm antenna radiation or alter feed impedance. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI RF/mixed-signal layout](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Espressif ESP32-H2 layout (device-specific)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html)
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
