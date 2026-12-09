# Ground stitching

## Engineering practice
Stitch same-reference structures where low impedance connections are needed; account for plane perforation. Stitching is distinct from mandatory per-pin ground escape. Under the [physical layout policy](../routing/physical-acceptance.md), each ordinary SMD GND pad gets its own distinct off-pad via, preferably straight along the pad normal in a coherent aligned row. Do not count a common ground via for two pins. Center intentional thermal vias on their exposed-pad lands.

## Inspection and acceptance
Check net/span, filled connections, pitch and field behavior. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
More vias are not always better. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [R](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Q](https://www.analog.com/en/resources/app-notes/smt-assembly-and-pcb-design-guidelines-for-maxims-standard-wirebonded-quad-flatpack.html)
