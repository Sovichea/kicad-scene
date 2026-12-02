---
name: mechanical-additive
description: Design functional parts and enclosures for FFF/FDM, SLA, SLS and other additive processes; use for print orientation, anisotropy, layer settings, wall thickness, supports, tolerances, inserts, calibration and slicer validation.
---

# mechanical-additive

## Workflow

Choose process and exact material before final dimensions. Obtain printer, nozzle, layer height, material and slicer profile, then calibrate fit features on coupons. Design load paths with process-specific anisotropy and surface limitations. Review actual sliced toolpath and build orientation; print/test representative parts before claiming fit, strength or sealing.

Discover existing compatible CAD/slicer/solver tools and verify version and capabilities before using them; do not assume automated provisioning exists. Obtain permission for global installation. Keep parametric source as design authority and STEP as exchange artifact; STL/3MF or slicer output is manufacturing derivative. Maintain explicit units, coordinate frames, datums, material and process, source fingerprints, tolerance and baseline. Preserve unrelated user files. Coordinate with kicad-engineering and relevant electrical specialists for PCB fit, RF, EMC, thermal and safety. Do not implement mechanical CAD or FEM inside kicad-scene.

## Evidence discipline

Separate observed geometry, analytical estimates, simulation with assumed/extracted parameters, coupon tests and complete product tests. Define acceptance limits from actual requirements and supplier data; report unsupported checks as pending. No blanket certification, IP rating, lifetime, flame or safety claim from a CAD fit, slice or simulation. Design for safe assembly, and use qualified review for safety-critical products.

## Select relevant references

Read only the topics required by the task. Multiple mechanical/electronic specialties may apply.

- [Choose an additive process](references/additive/process-selection.md)
- [FDM orientation and strength](references/additive/fdm-orientation.md)
- [Wall thickness and perimeters](references/additive/walls-perimeters.md)
- [Infill and local reinforcement](references/additive/infill-and-local-reinforcement.md)
- [Overhangs, bridges and supports](references/additive/overhangs-supports.md)
- [Fit and clearance calibration](references/additive/tolerance-coupons.md)
- [Printed holes and threads](references/additive/holes-and-threads.md)
- [Heat-set inserts in printed parts](references/additive/heat-set-inserts.md)
- [Printed snap fit adaptation](references/additive/snap-fits.md)
- [Shrinkage, warpage and dimensional stability](references/additive/warpage-and-shrinkage.md)
- [SLA/resin enclosure design](references/additive/sla-design.md)
- [SLS enclosure design](references/additive/sls-design.md)
- [Leakage and sealing of printed enclosures](references/additive/sealing-printed-parts.md)
- [Slicer validation and print release](references/additive/slicer-and-release.md)
