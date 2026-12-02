# Switching placement

## Engineering practice
Identify topology-specific high di/dt commutation loop; cluster FETs/diode and associated cap, reserve quiet feedback.

## Inspection and acceptance
Inspect loop and switch-node copper; model parasitics. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Inductor proximity alone is insufficient. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [F](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
- [P](https://www.analog.com/en/resources/app-notes/an-136.html)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
