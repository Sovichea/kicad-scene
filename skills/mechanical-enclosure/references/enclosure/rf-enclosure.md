# Antenna and RF-transparent regions

## Engineering practice

Preserve antenna-specific all-layer and enclosure clearance, ground counterpoise and orientation. Account for plastic dielectric, metal fasteners, conductive filler, paint, cable and battery near antenna.

## Inspection and acceptance

Inspect full 3D keepout and measure match plus efficiency/range on representative assembled enclosure.

Record exact model revision, process, material, operating condition, numerical requirement, tolerance and acceptance method. Use CAD/kernel queries for factual geometry and appropriate independent tests for mechanical/electrical consequences.

## Limits

RF-transparent is material/frequency-dependent; a plastic enclosure can still detune antenna. Do not replace exact supplier or applicable product requirements with generic guidance. If evidence is unavailable, explicitly leave the check open.

## References

- [Espressif ESP32-H2 hardware layout (device-specific; obtain antenna/module data)](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32h2/pcb-layout-design.html)
- [KiCad PCB editor, mechanical model export](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
