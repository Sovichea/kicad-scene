# Via in pad and microvias

## Engineering practice
The manager's [mandatory physical layout policy](../routing/physical-acceptance.md)
prohibits ordinary-pin via-in-pad. Use off-pad fanout and short, adequately sized connections
to via drops; do not put drilled vias in ordinary solderable lands. IC exposed thermal pads are exempt; intentional thermal-via arrays are allowed with solid copper and an appropriate solder/assembly process. Generic filled/capped via-in-pad technology is not permission
to use it on these designs. A conflicting manufacturer footprint or process
requirement is an escalation, not an implicit exception.

## Inspection and acceptance
Review fanout, paste, pad/via process and production capability. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Open via-in-pad can wick solder; stacked microvias require qualification. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [R](https://www.analog.com/en/resources/technical-articles/pcbs-layout-guidelines-for-rf--mixedsignal.html)
- [Q](https://www.analog.com/en/resources/app-notes/smt-assembly-and-pcb-design-guidelines-for-maxims-standard-wirebonded-quad-flatpack.html)
