# Guard rings

## Engineering practice
Use driven guard at suitable low-impedance potential near sensitive node to reduce leakage; consider both surfaces, via leakage and guard stability.

## Inspection and acceptance
Estimate leakage vs voltage/humidity, verify guard connection and driver load; test with clean board. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Grounded shield and driven guard serve different functions. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI mixed-signal PCB layout](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI precision amplifier layout](https://www.analog.com/en/resources/technical-articles/layout-for-precision-op-amps.html)
- [ADI high-speed PCB layout](https://www.analog.com/en/resources/analog-dialogue/articles/high-speed-printed-circuit-board-layout.html)
- [TI Kelvin current sensing](https://www.ti.com/document-viewer/lit/html/SSZT341/important_notice)
