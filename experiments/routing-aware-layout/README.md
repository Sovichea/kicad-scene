# Generic PCB geometry and bounded routing

This directory retains the reusable `pcb-geometry/1` model and independent auditor, the C++ corridor kernel, bounded two-terminal routing transactions, a standalone fixture and regression tests, and a narrow template-backed native exporter. Use the public buck-converter benchmark for end-to-end authoring and SVG rendering. No automatic whole-board router, native zone fill or fabrication qualification is implied.

```sh
python -m pip install -r requirements-experiment.txt
g++ -O3 -shared -fPIC corridor.cpp -o corridor.so
python -m unittest -v test_geometry_v11.py
```

Run the commands from this directory. For the current greenfield workflow, see [buck converter](../buck-converter/README.md). Earlier exploratory data and project-specific adapters are not part of the active tree.
