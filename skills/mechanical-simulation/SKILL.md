---
name: mechanical-simulation
description: Plan, execute and interpret structural, contact, fatigue, thermal, modal and tolerance simulations for CAD and PCB enclosures; use for snap-fit force/strain, bosses, load paths and reproducible validation.
---

# mechanical-simulation

## Workflow

Select the simplest valid model and extract actual parametric CAD geometry. Record material/process properties, loads, constraints, contact/friction, mesh and evidence class. Use analytical benchmark and convergence checks; model large deflection/contact and anisotropy where necessary. Simulation cannot establish unmeasured printed strength, service life or product certification.

Discover existing compatible CAD/slicer/solver tools and verify version and capabilities before using them; do not assume automated provisioning exists. Obtain permission for global installation. Keep parametric source as design authority and STEP as exchange artifact; STL/3MF or slicer output is manufacturing derivative. Maintain explicit units, coordinate frames, datums, material and process, source fingerprints, tolerance and baseline. Preserve unrelated user files. Coordinate with kicad-engineering and relevant electrical specialists for PCB fit, RF, EMC, thermal and safety. Do not implement mechanical CAD or FEM inside kicad-scene.

## Evidence discipline

Separate observed geometry, analytical estimates, simulation with assumed/extracted parameters, coupon tests and complete product tests. Define acceptance limits from actual requirements and supplier data; report unsupported checks as pending. No blanket certification, IP rating, lifetime, flame or safety claim from a CAD fit, slice or simulation. Design for safe assembly, and use qualified review for safety-critical products.

## Select relevant references

Read only the topics required by the task. Multiple mechanical/electronic specialties may apply.

- [Mechanical model and evidence selection](references/simulation/model-selection.md)
- [CAD-to-mesh verification](references/simulation/geometry-and-mesh.md)
- [Material constitutive models](references/simulation/material-models.md)
- [Loads and boundary conditions](references/simulation/loads-and-boundaries.md)
- [Mesh convergence and singularities](references/simulation/mesh-convergence.md)
- [Nonlinear snap-fit simulation](references/simulation/snap-fit-contact.md)
- [Fastener and boss structural analysis](references/simulation/fastener-and-boss.md)
- [Thermal and enclosure airflow analysis](references/simulation/thermal-and-airflow.md)
- [Modal, shock and fatigue assessment](references/simulation/modal-shock-fatigue.md)
- [Reproducible simulation and test evidence](references/simulation/reproducible-evidence.md)
