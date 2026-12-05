# Sensor-filter redesign candidate

The existing 10 kΩ / 10 kΩ divider and 100 nF shunt capacitor give
nominal 0.5 gain and a 318.31 Hz pole for ideal source and high-impedance
load. Actual sensor voltage, ADC input/acquisition requirements, resistor
tolerance and capacitor bias remain unspecified. Keep all eight unused
header pins explicitly unconnected. Native schematic review is pending.

Preserve the 40 × 24 mm board and prior J1/J2 poses [5,5] and [35,5],
angle 0. These are inherited reference-demo proposals, not new mechanical
approval. R1 [24,5] angle 0; R2 [27,7.5] angle 90; C1 [30,7.5] angle 90.
Place the divider near the ADC, keep the filtered node short, and route
the shunts perpendicular to the signal trunk. Signal widths 0.3 mm,
ground width 0.4 mm; generous low-current geometry choices, not calculated
current limits. Two 0.55/0.25 mm ground vias, no signal vias or signal
tracks on either inner plane or bottom.

Preliminary independent local conservative footprint geometry check:
seven physical links, 13 segments, 65.490874 mm copper, two vias, minimum
foreign-copper clearance 0.65 mm, no courtyard overlaps, drill clearance
at least 0.25 mm and edge clearance at least 0.3 mm. Each of the seven
fixed branch additions was checked in order. This is not a completed
kicad-scene checkpoint invocation, native DRC, or native image review.

The generator emits exact authored branch deltas. Replay binds them to the
generated placement, uses the PR #10 checkpoint acceptance function,
retains per-branch reports and SVGs, and requires full pre-fill connectivity.
It does not claim interactive routing or run a whole-board router. Production
plane fill, actual replay, native project export, ERC/DRC/parity, final
renders and manufacturing files must be validated on the exact revision.
The inherited export is historical; do not publish until reviewed.
