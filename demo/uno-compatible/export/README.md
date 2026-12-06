# Uno-compatible routed candidate preview

Routed copper replay on the official Arduino UNO Rev3e outline, 68.58 x
53.34 mm. The preview is generated from the reviewed
[`layout-source`](../source/layout-source/README.md) copper, the corrected
schematic and the committed placement record. It is a diagnostic candidate,
not a routing pass, electrical qualification or manufacturing release.

[Top PCB preview](render/pcb-top.png) | [Top 3D](render/pcb-top-3d.png) |
[Bottom 3D](render/pcb-bottom-3d.png)

The editable native project and filled copper stay under the ignored `outputs/`
directory. Reproduce the preview from the repository root:

```sh
python demo/uno-compatible/source/build-routed-preview.py --output outputs/uno-routed --publish
```

The command regenerates the schematic, reconstructs the native placement
parent, replays the reviewed copper, fills the zones, writes
`outputs/uno-routed/routed/uno-compatible.review.html` and publishes the PNGs
above. KiCad 10 and CairoSVG are required for the native renders.
