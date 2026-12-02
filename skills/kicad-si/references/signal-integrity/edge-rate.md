# Edge rate

## Engineering practice
Classify interconnect by transition time, electrical length, topology, source impedance and receiver tolerance rather than clock frequency. Compare one-way flight time with edge time; if appreciable, use distributed models.

## Inspection and acceptance
Calculate delay using layer velocity; simulate real driver and load at process/voltage/temperature corners. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
No universal length cutoff or frequency threshold. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [KiCad PCB editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
