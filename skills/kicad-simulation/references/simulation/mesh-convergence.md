# Mesh convergence

## Engineering practice
Refine around gaps, vias, corners and thin layers using solver-appropriate mesh; test mesh/time/domain convergence over relevant spectrum.

## Inspection and acceptance
Record refinement results and predeclared metric tolerances; reject below-noise differences. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
A solver completing successfully is not proof of numerical convergence. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ngspice documentation](https://ngspice.sourceforge.io/docs.html)
- [openEMS documentation](https://docs.openems.de/en/latest/intro.html)
- [KiCad PCB Editor documentation](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
