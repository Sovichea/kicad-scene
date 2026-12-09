# Review or modify an existing project

Use a separate working copy. Identify the exact schematic, board and project
settings. Record baseline hashes and scope. For an existing native project,
native files are the source; for an authored pcb-geometry/1 board, preserve
its intent and native component definitions. Do not regenerate an existing
board solely to move a field or component.

```sh
kicad-scene build project.kicad_pro -o outputs/baseline
kicad-scene lint project.kicad_pro
kicad-scene zoom board.kicad_pcb --near U1 --radius 12
kicad-scene nearest board.kicad_pcb --ref U1 --layer F.Cu --limit 5
```

Read index.json and findings.txt first. Use local queries and stable IDs.
A probe is a hypothetical supported geometry change, not an electrical
connectivity guarantee. Suggest only addresses documented geometric defects.
Use supported UUID-scoped authoring edits where available; keep unrelated
objects and bytes. Do not assume arbitrary native PCB editing or native
template patch export is supported by the experimental bounded router.

Preserve connectors, mounting holes and other mechanical anchors exactly.
Report alignment/access defects without silently moving them. For a
mechanical redesign, obtain approved manual poses and an updated anchor
manifest before moving anchors and rerouting affected copper. See the
[mechanical placement gate](../../kicad-layout/references/placement/mechanical.md).

After an authorized edit, rebuild to a different snapshot and compare:
```sh
kicad-scene review outputs/baseline/scene.json outputs/candidate/scene.json --changed
```
Check new/worsened findings, connectivity and parity, constraints and fill
freshness. Refill changed zones and verify final copper. See
[verification](verification.md). Preserve pre-existing findings unless their
repair is in scope. Report any remaining or unsupported checks.
