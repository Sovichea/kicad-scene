---
name: kicad-power
description: Design and review power electronics PCB layouts for buck, boost, buck-boost, flyback, switch nodes, gate drive, feedback, current sensing and filter stability.
---

# kicad-power

## Workflow

Map actual current paths for every switch state. Locate commutation loops, high dv/dt nodes and gate returns before placement. Preserve quiet sensing/compensation; verify stress, loss, thermal and stability at operating corners. Obtain exact converter reference layout and evaluate safety for high-energy or isolated stages. For routed DC input and output distribution, use the project-level PDN solver and inspect actual filled copper; it does not replace switch-loss, stability or thermal analysis.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### power electronics

- [boost](references/power-electronics/boost.md)
- [buck boost](references/power-electronics/buck-boost.md)
- [buck](references/power-electronics/buck.md)
- [current sensing](references/power-electronics/current-sensing.md)
- [feedback and compensation](references/power-electronics/feedback-and-compensation.md)
- [flyback](references/power-electronics/flyback.md)
- [gate drive](references/power-electronics/gate-drive.md)
- [input output filters](references/power-electronics/input-output-filters.md)
- [power stage validation](references/power-electronics/power-stage-validation.md)
- [switch node](references/power-electronics/switch-node.md)

## Optimizer power-stage intent

Classify VIN, VOUT, PGND, switch node, bootstrap, feedback, compensation and current-sense nets by their circuit function and device reference layout. Protect the switching loop topology and bounded switch-node area; do not let quiet-rail copper expansion alter them. Specify actual pad escape widths and allowed polygon envelopes, current paths, placement mobility and return connections. Review any proposed reroute of a power-stage net before accepting it, even when the optimizer reports zero geometric violations.
