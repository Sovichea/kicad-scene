# Return current vias

## Engineering practice
Provide nearby same-reference connections at transitions, or a designed reference-transfer path. For each SMD ground pad or exposed pad that depends on the plane, provide a nearby dedicated via and a short copper connection to the intended reference where the device and return path require it. Keep required component return vias separate from removable stitching.

## Inspection and acceptance
Inspect actual filled copper and return topology, including pad-to-plane connections, even when DRC passes. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Never short independent reference domains. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [R](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Q](https://www.analog.com/en/resources/app-notes/smt-assembly-and-pcb-design-guidelines-for-maxims-standard-wirebonded-quad-flatpack.html)
