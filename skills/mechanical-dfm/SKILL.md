---
name: mechanical-dfm
description: Design mechanical products for manufacturing and assembly; use for injection molding, machining, sheet metal, tooling, draft, undercuts, tolerance stackups, drawings and production transition.
---

# mechanical-dfm

## Workflow

Select manufacturing process before finalizing features and tolerance. Consult actual supplier design rules, design for access, repeatability and yield, and separate functional critical dimensions from cosmetic/general ones. Verify native CAD and drawings against supplier capabilities and first-article inspection. Do not silently adapt prototype geometry into production.

Discover existing compatible CAD/slicer/solver tools and verify version and capabilities before using them; do not assume automated provisioning exists. Obtain permission for global installation. Keep parametric source as design authority and STEP as exchange artifact; STL/3MF or slicer output is manufacturing derivative. Maintain explicit units, coordinate frames, datums, material and process, source fingerprints, tolerance and baseline. Preserve unrelated user files. Coordinate with kicad-engineering and relevant electrical specialists for PCB fit, RF, EMC, thermal and safety. Do not implement mechanical CAD or FEM inside kicad-scene.

## Evidence discipline

Separate observed geometry, analytical estimates, simulation with assumed/extracted parameters, coupon tests and complete product tests. Define acceptance limits from actual requirements and supplier data; report unsupported checks as pending. No blanket certification, IP rating, lifetime, flame or safety claim from a CAD fit, slice or simulation. Design for safe assembly, and use qualified review for safety-critical products.

## Select relevant references

Read only the topics required by the task. Multiple mechanical/electronic specialties may apply.

- [Manufacturing process and volume](references/dfm/process-and-volume.md)
- [Injection molded wall thickness](references/dfm/molded-wall-thickness.md)
- [Draft, parting and ejection](references/dfm/draft-and-parting.md)
- [Molded ribs, bosses and gussets](references/dfm/ribs-and-bosses.md)
- [Undercuts, slides and tooling](references/dfm/undercuts-and-tooling.md)
- [Gates, weld lines and shrinkage](references/dfm/gate-weld-line-shrink.md)
- [CNC machining and tool access](references/dfm/cnc-tool-access.md)
- [Sheet-metal enclosure design](references/dfm/sheet-metal.md)
- [Tolerance stackups and datums](references/dfm/tolerance-stackup.md)
- [Design for assembly and service](references/dfm/assembly-design.md)
- [Production drawings and inspection](references/dfm/drawings-and-inspection.md)
- [Prototype-to-production transition](references/dfm/production-transition.md)
