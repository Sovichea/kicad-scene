# Ethernet

## Engineering practice
Follow exact PHY/magnetics/connector guide; distinguish MDI pairs from MAC bus, preserve isolation/center taps, chassis termination and required common-mode components.

## Inspection and acceptance
Verify pair impedance, magnetics pinout, MDI balance, isolation and link test. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not arbitrarily bond PHY ground across transformer isolation. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [TI ESD layout](https://www.ti.com/lit/an/slva680a/slva680a.pdf)
