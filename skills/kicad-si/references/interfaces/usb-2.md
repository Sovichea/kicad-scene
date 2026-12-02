# Usb 2

## Engineering practice
Use actual USB speed/PHY guidance; route D+/D- as specified, maintain reference and symmetry, avoid test stubs; place low-capacitance ESD at entry. Type-C CC/VBUS role and orientation are separate requirements.

## Inspection and acceptance
Verify differential impedance, topology, skew, receiver/eye where relevant and VBUS/CC behavior. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not assume USB 2 FS and HS have identical electrical routing demands. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [TI ESD layout](https://www.ti.com/lit/an/slva680a/slva680a.pdf)
