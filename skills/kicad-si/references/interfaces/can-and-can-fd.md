# Can and can fd

## Engineering practice
Use transceiver rated for bus and common-mode conditions; place bus termination at true cable ends and minimize stubs, route balanced and protect entry.

## Inspection and acceptance
Model topology, cable impedance and edge rates; verify differential waveform, faults and EMC. Inspect actual pin, net, layer and route geometry with targeted scene/native queries as applicable; distinguish measured geometry from modeled electrical behavior.

## Limits
Do not terminate every node; CAN FD data phase can be more demanding. Source numerical constraints from the exact component/interface and actual stackup; record assumptions, tolerance and test method.

## References
- [TI SPRAAR7J high-speed interface layout](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [TI selectable CAN termination reference](https://www.ti.com/tool/TIDA-01238)
- [TI ESD layout](https://www.ti.com/lit/an/slva680a/slva680a.pdf)
