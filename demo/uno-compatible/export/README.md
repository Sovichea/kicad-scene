# Uno-compatible routed candidate preview

Routed copper replay on the official Arduino UNO Rev3e outline, 68.58 x
53.34 mm. This is a reviewed gallery export generated from the
[`layout-source`](../source/layout-source/README.md) copper, the corrected
schematic and the committed placement record. It is a diagnostic candidate,
not a routing pass, electrical qualification or manufacturing release.

[Top PCB preview](render/pcb-top.png) | [Top 3D](render/pcb-top-3d.png) |
[Bottom 3D](render/pcb-bottom-3d.png)

The current reproducible workflow is the standalone demo generator:

```sh
kicad-scene generate all demo/uno-compatible
```

It writes the native project, fresh renders, PDN results and review HTML under
the ignored `build/` directory. The older direct preview command remains for
maintainers:

```sh
python demo/uno-compatible/source/build-routed-preview.py --output outputs/uno-routed --publish
```

It reconstructs the native placement parent, replays the reviewed copper,
fills the zones and publishes the PNGs above. KiCad 10 and CairoSVG are
required for native renders. Editable native projects and filled copper stay
outside Git.
