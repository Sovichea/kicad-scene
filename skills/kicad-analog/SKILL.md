---
name: kicad-analog
description: Design and review precision analog, mixed-signal and high-speed analog PCBs, ADC/DAC, voltage references, guard rings, Kelvin sensing, feedback and noise.
---

# kicad-analog

## Workflow

Identify input impedance, bandwidth, error/noise budget, common-mode and sampling behavior. Place sensitive and reference components by actual pins, preserve quiet returns and minimize parasitics/leakage/thermal gradients. Validate transfer, settling, noise, drift and stability with appropriate models and tests.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### analog

- [adc front end](references/analog/adc-front-end.md)
- [analog noise](references/analog/analog-noise.md)
- [dac output](references/analog/dac-output.md)
- [differential analog](references/analog/differential-analog.md)
- [grounding and partition](references/analog/grounding-and-partition.md)
- [guard rings](references/analog/guard-rings.md)
- [high speed amplifier](references/analog/high-speed-amplifier.md)
- [kelvin sensing](references/analog/kelvin-sensing.md)
- [precision amplifier](references/analog/precision-amplifier.md)
- [sensor inputs](references/analog/sensor-inputs.md)
- [thermal emf](references/analog/thermal-emf.md)
- [voltage reference](references/analog/voltage-reference.md)
