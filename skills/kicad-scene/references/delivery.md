# Zone filling and native project delivery

Use a separate output path. Confirm that the board records complete native
footprint definitions; missing assets must fail export, not be hidden with
placeholder pads. Keep the selected manufacturer profile, dataset, stackup
and project rules consistent across all operations.

## PCB worksheet position

When converting a kicad-scene board into a new `.kicad_pcb`, place the
entire board inside the selected KiCad worksheet with clearance from the
frame and title block. Centre it in the usable sheet area by default.
Treat a scene origin of `(0, 0)` as a board-local datum. Preserve an
explicitly required KiCad coordinate datum.

Apply one translation to the complete board geometry, including the outline,
footprints, holes, copper, zones and keepouts. Record the offset from scene
coordinates to KiCad coordinates and use it when comparing approved anchors.
Apply the translation before final fill and verification. Inspect the
exported board in PCB Editor or a native plot with the worksheet frame
visible, and confirm that the board dimensions and relative geometry agree
with the source.

## Export and verification

For an authored internal board, the following is an example using a four-layer
profile. Replace it with the actual verified selection. Use one output stem
for coherent schematic, board and project files.
```sh
kicad-scene export-native routed.json -o delivery/project.kicad_pcb --schematic project.kicad_sch --project delivery/project.kicad_pro --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed
kicad-scene fill delivery/project.kicad_pcb -o delivery/project-filled.kicad_pcb --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed
kicad-scene parity delivery/project.kicad_sch --board delivery/project-filled.kicad_pcb --strict
kicad-scene drc delivery/project-filled.kicad_pcb --require-current-zones --strict --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed
```
For native delivery, ensure the filled board has its matching project rules,
schematic and local library tables. Keep the generated fill evidence sidecar
beside the exact board it verifies. If a different output stem is used,
explicitly verify the final matching project and associated files; do not
assume naming is automatic. Preserve complete native libraries and provenance.
Compare the final serialized board to the approved mechanical placement
manifest: connector mating/access face alignment, orientation, mounting
hole geometry, outline, datums and keepouts. Record deviations and approval
revision. Native locks, where supported, supplement the actual pose check.
Mechanical acceptance remains open if evidence is missing, even when
routing and DRC pass. See the
[mechanical placement gate](../../kicad-layout/references/placement/mechanical.md).

Inspect actual renders and warnings. Run optional native ERC/DRC on the
final coherent project when available. Refill after relevant changes.
Report the final artifact paths, connectivity, rule coverage, native status
and unresolved engineering or fabrication checks. No clean DRC result
guarantees physical functionality or manufacturer acceptance.
