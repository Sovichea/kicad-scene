# Evidence and reproduction

## Engineering practice
Store native revision/fingerprints, generator, solver versions, inputs, outputs, plots, convergence and explicit evidence class; cache bulky outputs separately.

Write a Markdown result page beside each simulation input. Include the intention,
a drawing of the actual simulated model, solver and version, setup and
measurement conditions, a reproducible command, plots with labeled axes and
units, and the assumptions, limitations and design implications. Keep generated
logs under a recorded output path, update the page when the input or results
change, and distinguish simulation from measurement.

## Inspection and acceptance
Re-run selected cases and verify numerical results, metadata and scene geometry; use independent physical tests where required. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
No simulated result should be described as measured hardware or product compliance. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ngspice documentation](https://ngspice.sourceforge.io/docs.html)
- [openEMS documentation](https://docs.openems.de/en/latest/intro.html)
- [KiCad PCB Editor documentation](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
