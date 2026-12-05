# buck-converter export

**Status: pending generated native-verified export.**

This directory is reserved for the complete native KiCad project,
manufacturing files and verification reports. No generated PCB or
fabrication files are asserted to exist yet. Build from the repository
root with KiCad 10 installed:

```sh
python tools/build_demo.py buck-converter --output outputs/buck-converter --publish
```

Only a complete verified candidate replaces this directory. Do not
fabricate from an incomplete build or use historical files as a
substitute for the new design.
