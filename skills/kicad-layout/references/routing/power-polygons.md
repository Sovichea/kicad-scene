# Intentional power copper geometry

## Engineering practice

Use explicitly shaped copper polygons for long-distance or high-current power
paths, following the exact manufacturer-recommended layout where applicable.
Copper geometry is part of the circuit. Define source and load pads, operating
scenarios, branch currents, return paths and voltage/thermal budgets before
selecting the route. Use the actual available routing space on permitted layers.

A polygon need not be symmetric, uniform-width or consistent in shape. It may
expand around an input or output pad, narrow through a constrained corridor,
bend, branch and expand again. Legal constrictions are valid design choices,
not automatic failures. Prefer deliberate boundaries to an unrestricted
power pour that connects every pad but hides the actual current paths.
Preserve useful ground reference planes and intentional local thermal/power
regions; not every low-current branch needs a polygon.

## Inspection and acceptance

- Inspect actual copper after clearance and fill, not zone outlines alone.
  Trace source-to-load paths and identify significant necks, current-sharing
  junctions, pad connections, thermal spokes and via transitions.
- Record the location, layer, geometry and rationale of deliberate
  constrictions and the applicable load cases. Size via banks and branches
  from the electrical requirements, not minimum fabrication dimensions.
- Use scoped geometry/checkpoint verification for authored polygons; retain
  the parent, candidate, actual layer views and independent connectivity/DRC
  evidence. Do not bypass existing critical-path approval gates.
- Evaluate actual copper geometry using appropriate DC resistance/current
  distribution, thermal and dynamic PDN analysis. Accept a constriction when
  applicable requirements pass; if required evidence is absent, mark the
  qualification pending. No universal width, symmetry or via-count rule.
- Recheck critical paths after later routing and final fill; new constrictions
  or material changes reopen the affected review.

## Limits

Total copper area, DRC and continuity do not establish electrical performance.
A geometry-derived resistance proxy is not a field, thermal or transient
simulation. Record actual stackup, copper/plating, load assumptions, model
limits and source of numerical requirements. Use external simulation where
the installed tools lack coverage.

## References

- [Power plane neckdowns](../../../kicad-pi/references/power-integrity/power-plane-neckdowns.md)
- [PDN validation](../../../kicad-pi/references/power-integrity/pdn-validation.md)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [KiCad PCB Editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
