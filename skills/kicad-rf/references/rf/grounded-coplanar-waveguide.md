# Grounded coplanar waveguide

## Engineering practice
Treat side grounds, gap, bottom reference and via fence as part of transmission-line cross-section.

## Inspection and acceptance
Solve actual width/gap/ground thickness, verify stitching and S-parameters. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Changing side copper or fence changes impedance; cannot reuse microstrip width blindly. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI RF/mixed-signal layout](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Espressif ESP32-H2 layout (device-specific)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html)
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
