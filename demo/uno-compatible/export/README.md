# uno-compatible export

**Status: pending generated native-verified export.**

This directory is reserved for the complete native KiCad project,
manufacturing files, rendered schematic and PCB previews, and verification reports. No generated PCB or
fabrication files are asserted to exist yet. Build from the repository
root with KiCad 10, component 3D models and rsvg-convert installed:

```sh
python tools/build_demo.py uno-compatible --output outputs/uno-compatible --publish
```

Only a complete verified candidate replaces this directory. The generated layout is project/, render/, manufacturing/ and verification/. Render includes all schematic sheets (SVG/PNG), top/bottom/all-copper/inner-layer plots (SVG/PNG) and top/bottom native 3D previews. No stale previews are used to satisfy the gate. Do not
fabricate from an incomplete build or use historical files as a
substitute for the new design.
