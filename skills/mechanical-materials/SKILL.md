---
name: mechanical-materials
description: Select and evaluate engineering materials for enclosures and printed or molded parts; use for PLA, PETG, ABS, ASA, PA, PC, TPU, composites, temperature, creep and environmental compatibility.
---

# mechanical-materials

## Workflow

Select exact grade and manufacturing process from operating temperature, load, strain/cycles, environment, appearance and electrical/RF needs. Obtain relevant property curves, distinguish test orientation and conditioning, and qualify actual manufactured parts. Do not use generic material-name values as certified design allowables.

Discover existing compatible CAD/slicer/solver tools and verify version and capabilities before using them; do not assume automated provisioning exists. Obtain permission for global installation. Keep parametric source as design authority and STEP as exchange artifact; STL/3MF or slicer output is manufacturing derivative. Maintain explicit units, coordinate frames, datums, material and process, source fingerprints, tolerance and baseline. Preserve unrelated user files. Coordinate with kicad-engineering and relevant electrical specialists for PCB fit, RF, EMC, thermal and safety. Do not implement mechanical CAD or FEM inside kicad-scene.

## Evidence discipline

Separate observed geometry, analytical estimates, simulation with assumed/extracted parameters, coupon tests and complete product tests. Define acceptance limits from actual requirements and supplier data; report unsupported checks as pending. No blanket certification, IP rating, lifetime, flame or safety claim from a CAD fit, slice or simulation. Design for safe assembly, and use qualified review for safety-critical products.

## Select relevant references

Read only the topics required by the task. Multiple mechanical/electronic specialties may apply.

- [Material selection matrix](references/materials/selection-matrix.md)
- [PLA and low-temperature prototypes](references/materials/pla.md)
- [PETG functional parts](references/materials/petg.md)
- [ABS and ASA](references/materials/abs-and-asa.md)
- [Polyamide and nylon](references/materials/polyamide.md)
- [Polycarbonate and blends](references/materials/polycarbonate.md)
- [TPU and elastomers](references/materials/tpu-and-elastomers.md)
- [Fiber-filled and conductive polymers](references/materials/filled-polymers.md)
- [Thermal behavior, creep and aging](references/materials/temperature-creep-aging.md)
- [Electrical and environmental properties](references/materials/electrical-and-environmental.md)
