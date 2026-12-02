# Target impedance

## Engineering practice
Estimate allowed AC impedance from delta-V/delta-I over applicable spectrum; account for package/on-die behavior and transient frequency range.

## Inspection and acceptance
Compare modeled/measured PDN Z(f), DC drop and time-domain load step. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
A flat target is a design aid, not a universal regulator spec. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [ADI MT-101 decoupling](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)
- [ADI AN-1142 high-speed ADC PCB](https://www.analog.com/en/resources/app-notes/an-1142.html)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
