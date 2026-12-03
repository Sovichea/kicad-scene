# Buck converter: SVG-first greenfield benchmark

Task C/D first increment. This is a preview and geometry experiment, not a native KiCad board or a validated power supply. The 24 V to 3.3 V / 2 A circuit uses LMR33630ADDA, 6.8 uH, 100k/43.2k feedback, 10uF + 220nF input and four 22uF output capacitors. Datasheet: https://www.ti.com/lit/ds/symlink/lmr33630.pdf. Nominal input 24 V, assumed 18–30 V regulated source, no surge qualification.

Both schematic and PCB share one explicit electrical intent. Components are fetched from the pinned KiCad 10.0.8 public catalog, including derived symbol inheritance; pin maps are verified before placement. The 50 x 30 mm board has four copper layers, explicit top-layer routes and an In1 ground plane with positive-terminal cutouts. No native project files are produced.

Run from the repository root:

```sh
mkdir -p outputs
node experiments/buck-converter/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/buck
python experiments/routing-aware-layout/geometry_route.py audit outputs/buck/board.json -o outputs/buck/audit.json
python experiments/buck-converter/check.py outputs/buck/audit.json
```

NumPy and Shapely >=2 required. The same command accepts a local compressed package directory. The independent auditor measures physical contact, clearance, placement and connectivity. All findings are unresolved until measured clean. Renderer output is a preview; conservative roundrect/oval pad envelopes, native rule parity, full zone fill, silk and drill checks, 3D, thermal and electrical verification remain limited or unimplemented. No fabrication approval. No general autorouter, arbitrary pad shape support or native export.
