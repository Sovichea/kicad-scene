# 24 V to 3.3 V / 2 A buck converter demo

## Generate this project

From the repository root, run `kicad-scene generate all demo/buck-converter` to
build the native project and quick offline review. Add `--full` for native
KiCad renders and the full preview, or `--pdn` when DC PDN results are needed.
Run `project`, `render`, `pdn` or `preview` after the command to select one
stage. Outputs are under this demo's `build/` directory. See the
[shared generation workflow](../README.md) for dependencies, offline catalog
selection and retry behavior. The original commands below are retained for
maintainer and historical reproduction.


This is an authored PCB candidate, not a validated power supply. The 24 V to 3.3 V / 2 A circuit uses LMR33630ADDA, 6.8 uH, 100k/43.2k feedback, 10uF + 220nF input and four 22uF output capacitors. Datasheet: https://www.ti.com/lit/ds/symlink/lmr33630.pdf. Nominal input 24 V, assumed 18–30 V regulated source, no surge qualification.

Both schematic and PCB share one explicit electrical intent. Components are fetched from the pinned KiCad 10.0.8 public catalog, including derived symbol inheritance; pin maps are verified before placement. The 50 x 30 mm board has four copper layers, explicit shaped top-layer power polygons, continuous In1.Cu and In2.Cu ground references, and a bottom-layer feedback-sense connection with ground fill. The production workflow can export a complete native project with project-local footprints and symbols.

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

The authored layout follows the device reference topology, rotated to preserve the connector positions. VIN, SW, VOUT and local PGND use deliberate copper polygons. C1 uses two short local ground connections; C2 retains the direct PGND loop. L1 and the terminal-aligned VIN+, VOUT+ and GND legends remain visible outside the component bodies; input and output ratings occupy separate free board areas. The shared build workflow fills the zones and checks actual copper, connectivity and the selected fabrication rules. Electrical qualification (including thermal and AC PDN performance) is still pending.

```sh
python tools/build_demo.py buck-converter --output outputs/buck
```

## Historical evidence

The following measured acceptance predates this refactor:

Commit `e70a319` was tested by the [Greenfield PCB benchmark](https://github.com/Sovichea/kicad-scene/actions/runs/47062949121). The artifact `buck-geometry` contains the exact schematic/top/ground-plane SVGs, board model, scene snapshot, intent, and independent audit. All seven named nets are single connected components, with 36/36 required pad links, zero modeled geometry findings, zero source-pad observations, and zero fixed placement overlaps. The schematic has 35 physical pins, 34 connected and one deliberate NC, 57 wire segments and zero crossings. Both PCB views report zero renderer warnings. The workflow artifact records identities and SVG hashes. The renderer reproducibility gate initially failed because the checked-in generated module was not byte-identical to TypeScript output; the generated files have been synchronized without changing their rendering semantics.

## Checked-in export

See [export/](export/). Generate and publish verified PNGs and reports:

```sh
python tools/build_demo.py buck-converter --output outputs/buck-converter --publish
```

Use `--manufacturing` to generate Gerber, drill, BOM and placement
files with KiCad in the local build directory. If verification fails, the previous checked-in export
is preserved; inspect the candidate in the output directory.
