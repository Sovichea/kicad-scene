# Hot plug inrush

## Engineering practice
Account for input capacitor charge, cable inductance, source current and connector sequencing; use suitable inrush/OV control.

## Inspection and acceptance
Model source and wiring with worst-case plug event, verify voltage overshoot and SOA. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Nominal steady-state rail rating is not hot-plug stress rating. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [TI SLVA680A ESD layout](https://www.ti.com/lit/an/slva680a/slva680a.pdf)
- [TI isolation design resources](https://www.ti.com/isolation/overview.html)
- [KiCad PCB Editor documentation](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
