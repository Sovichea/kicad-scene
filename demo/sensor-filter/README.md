# Passive sensor attenuator / low-pass filter

## Generate this project

From the repository root, run `kicad-scene generate all demo/sensor-filter` to
build the native project and quick offline review. Add `--full` for native
KiCad renders and the full preview, or `--pdn` when DC PDN results are needed.
Run `project`, `render`, `pdn` or `preview` after the command to select one
stage. Outputs are under this demo's `build/` directory. See the
[shared generation workflow](../README.md) for dependencies, offline catalog
selection and retry behavior. The original commands below are retained for
maintainer and historical reproduction.


A 10k/10k divider and 100n shunt capacitor give nominal 0.5 DC gain and
approximately 318 Hz pole for a low-impedance source and high-impedance
load. The 40 × 24 mm PCB uses two six-pin 2.54 mm headers and 0603
resistors/capacitor. Four pins on each header remain intentionally unused.
The generator places both connectors manually and locks their poses,
then replays fixed top-layer signal and ground branches through checkpoint
acceptance. Both inner layers are dedicated ground planes.

## Manufacturing configuration

All PCB candidates select JLCPCB `fr4-4l-o1-i0.5-standard-color-routed` and physical stackup
`JLC04161H-1080A`: four layers, nominal 1.6 mm FR4, 1 oz outer copper and
0.5 oz inner copper. The normalized physical sum is 1.54716 mm, including
the catalog copper and mask conventions. The built-in subset derives
from public JLCPCB data; `--dataset` accepts the full local normalized
archive. A profile is not a confirmed order or assembly quote.

The generator writes `board.json`, `fabrication.json` and PCB previews.
Mechanical positions are explicitly authored and locked reference-design
proposals, not user-approved enclosure fits. Routing, fill, native export
and strict verification must pass on the exact generated candidate.

```sh
python tools/build_demo.py sensor-filter --output outputs/sensor-filter
```

The earlier schematic-only fixture had three pin partitions and eight
intentional no-connects. The new physical layout, actual footprint
mapping, routing closure and native board must be verified afresh.
This is not a qualified ADC front end.

## Checked-in export

The [export/](export/) contains the published artifacts. To regenerate the
PNG previews and verification reports in a fresh output directory:

```sh
python tools/build_demo.py sensor-filter --output outputs/sensor-filter --publish
```

Use `--manufacturing` to generate Gerber, drill, BOM and placement
files with KiCad in the local build directory. If verification fails, the previous checked-in export
is preserved; inspect the candidate in the output directory.
