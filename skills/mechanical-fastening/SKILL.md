---
name: mechanical-fastening
description: Design plastic and mechanical joints, snap fits, screws, inserts, bosses, captured nuts, press fits, adhesives, hinges and retention; use for force, strain, creep, fatigue and serviceable assemblies.
---

# mechanical-fastening

## Workflow

Choose a retention mechanism from force, torque, life, material/process, environment and service requirements. Separate locating, clamping and shear functions when appropriate. Compute preliminary strain/force from explicit assumptions, check interference and assembly motion, then validate with representative material/process and measured retention or cycles. No universal snap clearance, screw torque or safety factor.

Discover existing compatible CAD/slicer/solver tools and verify version and capabilities before using them; do not assume automated provisioning exists. Obtain permission for global installation. Keep parametric source as design authority and STEP as exchange artifact; STL/3MF or slicer output is manufacturing derivative. Maintain explicit units, coordinate frames, datums, material and process, source fingerprints, tolerance and baseline. Preserve unrelated user files. Coordinate with kicad-engineering and relevant electrical specialists for PCB fit, RF, EMC, thermal and safety. Do not implement mechanical CAD or FEM inside kicad-scene.

## Evidence discipline

Separate observed geometry, analytical estimates, simulation with assumed/extracted parameters, coupon tests and complete product tests. Define acceptance limits from actual requirements and supplier data; report unsupported checks as pending. No blanket certification, IP rating, lifetime, flame or safety claim from a CAD fit, slice or simulation. Design for safe assembly, and use qualified review for safety-critical products.

## Select relevant references

Read only the topics required by the task. Multiple mechanical/electronic specialties may apply.

- [Joint architecture and load path](references/fastening/joint-selection.md)
- [Cantilever snap fits](references/fastening/cantilever-snap-fit.md)
- [Snap root fillet and tapered beam](references/fastening/snap-fit-root-and-taper.md)
- [Insertion and retention force](references/fastening/snap-insertion-retention.md)
- [Annular and ring snap joints](references/fastening/annular-snap-fit.md)
- [Torsional and U-shaped snap joints](references/fastening/torsional-and-u-snap.md)
- [Creep, relaxation and repeated assembly](references/fastening/creep-and-fatigue.md)
- [Screws and thread engagement](references/fastening/threaded-fasteners.md)
- [Threaded inserts and captive nuts](references/fastening/inserts-and-captured-nuts.md)
- [Press, clearance and sliding fits](references/fastening/press-and-sliding-fits.md)
- [Adhesives and welded joints](references/fastening/adhesives-and-welding.md)
- [Hinges, living hinges and latches](references/fastening/hinges-and-latches.md)
