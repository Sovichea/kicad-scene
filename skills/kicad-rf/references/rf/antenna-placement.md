# Antenna placement

## Engineering practice
Separate radiation region, feed and counterpoise; preserve manufacturer all-layer keepouts and enclosure clearance, avoid batteries/metal/cables.

## Inspection and acceptance
Inspect board/3D enclosure and test radiation efficiency, match and pattern. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not extend ground fence into prohibited radiation region. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI RF/mixed-signal layout](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Espressif ESP32-H2 layout (device-specific)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html)
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
