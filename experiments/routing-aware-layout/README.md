# Historical bounded routing research

The reusable routing capabilities from this directory have been promoted to
`src/kicad_scene/routing/` and are documented in
[docs/ROUTING.md](../../docs/ROUTING.md). This directory remains as historical
research evidence: the original C++ kernel, fixture, tests and template-backed
native exporter are preserved for reproducibility.

New work must use the production package, not these scripts. The production
router is still bounded; no general autorouter, fabrication approval or
universal zone fill is implied.

```sh
python -m pip install -r requirements-experiment.txt
g++ -O3 -shared -fPIC corridor.cpp -o corridor.so
python -m unittest -v test_geometry_v11.py
```

Run the commands from this directory. For the current greenfield workflow, see [buck converter](../buck-converter/README.md). Earlier exploratory data and project-specific adapters are not part of the active tree.
