# G1 revised anchor checkpoint (G1R)

The user supplied a revised mechanical anchor board. G1's original input remains immutable; G1R supersedes its anchor baseline for subsequent placement. An additional locked mechanical footprint and an approved change to an existing mechanical anchor pose were detected. All other original anchor records and non-footprint board sections are unchanged.

The existing inventory staging and audit tools were reused without source changes. Both stages preserve the approved schematic and project/library files. Independent inventory audit passed; all revised anchors and logical terminals match, and no unexpected components or pad-net differences were found. Native KiCad 10.0.8 reports zero schematic-parity issues, unchanged expected unrouted connections, and the same inherited silkscreen warnings. Repeated inventory staging produces identical bytes. This is an unplaced and unrouted checkpoint, not a fabrication deliverable.

Use G1R for G2. Reassess placement and reserved routing corridors using the updated mechanical geometry. Complete private input, comparison, staged project, reports and checksums are retained in the local G1R evidence archive, not Git. No source PCB coordinates, schematic or proprietary geometry are published. No production changes; full CI was not rerun for this documentation-only checkpoint.
