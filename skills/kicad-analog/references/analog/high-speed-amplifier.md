# High speed amplifier

## Engineering practice
Place feedback network at summing node, reduce parasitic capacitance and output-to-input coupling; follow recommended gain/feedback and load isolation.

## Inspection and acceptance
Simulate phase margin, peaking, settling and distortion with realistic device/parasitic model. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Ideal op-amp model cannot validate real stability. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI mixed-signal PCB layout](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI precision amplifier layout](https://www.analog.com/en/resources/technical-articles/layout-for-precision-op-amps.html)
- [ADI high-speed PCB layout](https://www.analog.com/en/resources/analog-dialogue/articles/high-speed-printed-circuit-board-layout.html)
- [TI Kelvin current sensing](https://www.ti.com/document-viewer/lit/html/SSZT341/important_notice)
