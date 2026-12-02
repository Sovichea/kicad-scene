---
name: mechanical-enclosure
description: Design electronic enclosures and integrated PCB assemblies; use for STEP integration, mounting, standoffs, connector cutouts, cable relief, lids, buttons, thermal airflow, sealing, RF, EMC, drop and serviceability.
---

# mechanical-enclosure

## Workflow

Start from product operating envelope, mechanical datums, populated PCB, component models, mating connector and access requirements. Establish assembly sequence and tolerance budgets before CAD. Design the base/lid and retention around real PCB geometry, then check static and swept interference, fastener access, temperature and RF/EMC tradeoffs. Keep actual STEP and parametric CAD authoritative; scene geometry is a 2D aid, not a 3D interference solver.

Discover existing compatible CAD/slicer/solver tools and verify version and capabilities before using them; do not assume automated provisioning exists. Obtain permission for global installation. Keep parametric source as design authority and STEP as exchange artifact; STL/3MF or slicer output is manufacturing derivative. Maintain explicit units, coordinate frames, datums, material and process, source fingerprints, tolerance and baseline. Preserve unrelated user files. Coordinate with kicad-engineering and relevant electrical specialists for PCB fit, RF, EMC, thermal and safety. Do not implement mechanical CAD or FEM inside kicad-scene.

## Evidence discipline

Separate observed geometry, analytical estimates, simulation with assumed/extracted parameters, coupon tests and complete product tests. Define acceptance limits from actual requirements and supplier data; report unsupported checks as pending. No blanket certification, IP rating, lifetime, flame or safety claim from a CAD fit, slice or simulation. Design for safe assembly, and use qualified review for safety-critical products.

## Select relevant references

Read only the topics required by the task. Multiple mechanical/electronic specialties may apply.

- [Product envelope and architecture](references/enclosure/requirements.md)
- [PCB STEP and mechanical datums](references/enclosure/pcb-step-datums.md)
- [PCB mounting and supports](references/enclosure/pcb-mounting.md)
- [Connector apertures and mating clearance](references/enclosure/connector-cutouts.md)
- [Cable routing and strain relief](references/enclosure/cable-strain-relief.md)
- [Buttons, displays, light pipes and user access](references/enclosure/buttons-and-displays.md)
- [Walls, ribs and rigidity](references/enclosure/walls-and-ribs.md)
- [Mounting bosses and gussets](references/enclosure/bosses-and-standoffs.md)
- [Lid, seam, locating features](references/enclosure/lid-and-seam.md)
- [Gaskets, O-rings and sealing surfaces](references/enclosure/sealing.md)
- [Ventilation and airflow](references/enclosure/ventilation.md)
- [Thermal paths and heat spreaders](references/enclosure/thermal-integration.md)
- [Antenna and RF-transparent regions](references/enclosure/rf-enclosure.md)
- [Shielding and chassis integration](references/enclosure/emc-enclosure.md)
- [Shock, drop and vibration](references/enclosure/shock-vibration.md)
- [Assembly, service and ergonomics](references/enclosure/assembly-service.md)
