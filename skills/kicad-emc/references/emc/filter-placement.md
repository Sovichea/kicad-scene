# Filter placement

## Engineering practice
Place filter at interface boundary with short shunt return; prevent dirty traces or fields bypassing clean side.

## Inspection and acceptance
Model insertion loss with real source/load/parasitics, inspect physical bypass paths. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Datasheet 50-ohm insertion loss may not reflect actual circuit impedance. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI mixed-signal PCB guidance](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
- [ADI RF and mixed-signal PCB guidance](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [TI SPRAAR7J high-speed layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [TI SLVA680A ESD layout](https://www.ti.com/lit/an/slva680a/slva680a.pdf)
