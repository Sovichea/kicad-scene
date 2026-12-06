# Passive ADC input filter

For an ideal voltage source and a high-impedance load, a 10 kOhm / 10 kOhm
divider has 0.5 DC gain and a Thevenin resistance of 5 kOhm. With 100 nF
from the divider output to ground, the pole is 1/(2*pi*5000*100e-9), or
318.31 Hz. Include the real sensor source impedance, ADC input impedance
and sampling acquisition time when applying these values. The nominal
pole alone does not establish ADC settling.

Keep the filtered node short and place the shunt capacitor close to the
ADC-facing connection. The sensor demo uses top-layer 0.3 mm signal
tracks and 0.4 mm ground branches, two 0.55 mm ground vias with 0.25 mm
drills, and two inner ground planes. Those widths are geometry choices
for the demo. Its generator replays seven authored branches against the
generated placement before filling the ground planes. Standalone ERC,
DRC and schematic-to-PCB parity passed on a fresh source build.

[Sensor filter design and build](../../../../demo/sensor-filter/README.md)
