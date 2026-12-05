# README demo image provenance

The gallery uses committed SVG previews and geometry-derived vector summaries. None of the PCB illustrations is a fabrication plot or a 3D photograph.

| Asset | Source | Transformation |
| --- | --- | --- |
| compact-radio.svg | [CI run 47072704797](https://github.com/Sovichea/kicad-scene/actions/runs/47072704797), artifact `compact-radio` (15701753906), `routed.json` and `routing-report.json` | Three views in a common top-view orientation: front pad geometry with no routed tracks, F.Cu and B.Cu tracks/pads/vias. Coordinates rounded to nearest 0.02 mm for documentation only. Internal fills, silkscreen and pad drill cutouts omitted. Source has 261 front, 65 back and 5 In2 track segments, 113 vias and 219 pads. Placement panel is a pad-only view of the accepted board, not a separate placement run. |
| buck-converter.svg | [CI run 47062949121](https://github.com/Sovichea/kicad-scene/actions/runs/47062949121), artifact `buck-geometry` (15698710333), `board.json` and `audit.json` | F.Cu track/pad/via overview; coordinates rounded to nearest 0.02 mm; inner plane, silk and pad drill cutouts omitted. Source has 41 tracks, 9 vias, 44 pads. |

The compact and buck summaries were produced from the audited JSON models, not from the native baseline or hypothetical drawings. Counts and acceptance status were read from the recorded audit files. The compact CI run was confirmed successful. These are pinned snapshots, not claims about untested future revisions. The full exact renderer SVGs are available in the linked artifacts while retained by GitHub; regenerate using the corresponding demo instructions if artifacts expire. The original native-radio image is retired. These remaining images are historical snapshots of the pre-refactor layouts, not proof of new stackup-aware acceptance.

For reproducibility, use the generators and acceptance commands in [compact radio](../../demo/compact-radio/README.md), [buck converter](../../demo/buck-converter/README.md). The gallery SVGs are documentation assets and intentionally simplify copper representation; never use them for clearance or manufacturing decisions.
