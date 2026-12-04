# Passive sensor attenuator / low-pass filter

A standalone schematic authoring fixture, independent of the Uno topology. A 10k/10k divider and 100n shunt capacitor produce nominal 0.5 DC gain and approximately 318 Hz pole for a low-impedance source and high-impedance load. This is a schematic test, not a qualified ADC front end. The two six-pin connectors intentionally leave four contacts each unused; no footprint assignments or PCB are claimed. Mirror-y on the input connector makes its pins face right. Local wires expose the divider and capacitor topology.

Run from repository root after building the fixture catalog as in the authoring CI workflow:

```sh
node experiments/sensor-filter/generate.mjs outputs/authoring-catalog/api/v1 outputs/sensor-filter
kicad-scene lint outputs/sensor-filter/sensor-filter.kicad_sch --no-fail
kicad-scene zoom outputs/sensor-filter/sensor-filter.kicad_sch --near R1 --radius 12
```

The generator refuses to overwrite an output directory and independently verifies three pin partitions and eight intentional no-connects. Native KiCad load, ERC, netlist export parity and SVG export pass in KiCad 10.0.8, with `PWR_FLAG` on the standalone GND reference. The output includes a project file, symbol table and exact symbol cache. The A4 page frame and title block are reserved by the authoring layer and rechecked by the scene audit. Physical validation is out of scope. CI compiles the catalog from native fixture files and uses real SHA-256; the committed preview was generated with the same source symbol geometry and a descriptor test harness, not a full installed official KiCad catalog.

## Optional native acceptance

```sh
python tools/verify_authoring_native.py --schematic outputs/sensor-filter/sensor-filter.kicad_sch --intent experiments/sensor-filter/native-intent.json --output outputs/sensor-native-acceptance
```
