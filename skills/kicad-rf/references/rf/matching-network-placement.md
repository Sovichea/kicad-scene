# Matching network placement

## Engineering practice
Place series elements in signal path and shunt elements with short ground connections; follow pin-level reference topology, preserve differential balance.

## Inspection and acceptance
Measure actual pads, stubs and ground vias; tune/model assembled layout. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not copy values from different stackup/package/band. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI RF/mixed-signal layout](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Espressif ESP32-H2 layout (device-specific)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html)
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
