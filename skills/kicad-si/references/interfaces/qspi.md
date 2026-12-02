# Qspi

## Engineering practice
Group data and clock by controller/flash timing, account for memory mode, package and direction changes; avoid branches and preserve reference.

## Inspection and acceptance
Verify read/write timing across layer delay, corners and controller sampling mode. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
QSPI/OSPI/DDR timing constraints are device-specific. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
