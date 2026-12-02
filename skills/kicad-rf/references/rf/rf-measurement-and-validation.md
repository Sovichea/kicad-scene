# Rf measurement and validation

## Engineering practice
Define reference plane, ports, calibration/de-embedding, fixtures, frequency span, power and operating modes before simulation/test.

## Inspection and acceptance
Compare converged EM results with calibrated VNA and radiated/functional measurements where required. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
S-parameter match does not prove link budget, spurious compliance or antenna efficiency. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI RF/mixed-signal layout](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Espressif ESP32-H2 layout (device-specific)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html)
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
