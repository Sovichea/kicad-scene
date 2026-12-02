# Spi

## Engineering practice
Budget clock-to-data timing and source/load topology; place master and slaves for short controlled paths, consider source-series damping on fast clock/data.

## Inspection and acceptance
Verify setup/hold and ringing at each endpoint, including MISO multidrop and chip-select. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
No universal maximum SPI trace length. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
