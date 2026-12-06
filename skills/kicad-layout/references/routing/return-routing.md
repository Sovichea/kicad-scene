# Return routing

## Engineering practice
Keep fast traces over intended continuous reference and design reference transfer at transitions.
Where an appropriate continuous ground plane is immediately available, prefer short local pad-to-plane connections over daisy-chaining ground pads solely for connectivity. Use shaped local ground polygons and distributed nearby vias where they reduce loop area, common impedance or current concentration. Retain direct local capacitor-to-device PGND copper where it improves the actual high-frequency commutation loop. Decide by current path, not by a blanket rule for or against top-layer ground copper. Size and place via groups for electrical, thermal and assembly requirements; do not assume a fixed via count.

## Inspection and acceptance
Inspect filled copper below route and vias, model if material. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Do not bridge isolation domains. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [P](https://www.analog.com/en/resources/app-notes/an-136.html)
