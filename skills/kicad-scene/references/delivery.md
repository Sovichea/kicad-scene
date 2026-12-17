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

For a manually authored **external native PCB**, `route --prepare` creates
a routing snapshot, not a footprint library. Do not ask ordinary
`export-native` to reconstruct its embedded footprints or use placeholder
pads. Copy the complete native project (matching schematic, project rules,
local libraries and assets) to an isolated directory. Remove only the
copied PCB from the destination to leave a new same-name output path, then
append the routed snapshot to its exact native source:

```sh
kicad-scene export-native routed.json --native-source SOURCE/board.kicad_pcb \
  -o CANDIDATE/board.kicad_pcb --format json
kicad-cli pcb drc --refill-zones --save-board --schematic-parity --format json \
  -o native-drc.json CANDIDATE/board.kicad_pcb
```

Repeat the manufacturer/profile/stackup/dataset selections used by
`route --prepare`; use `--preserve-native-fill` if preparation used
`--preserve-fill`, and repeat explicitly reviewed `--native-bare-testpad`
arguments if they were used. Writeback re-prepares the exact native input
and requires the recorded source SHA-256 and rules fingerprint to match.
It compares the immutable projection and requires existing copper and zone
definitions to be retained. It only adds straight tracks, full-stack vias
and simple zone outlines. No modifications or reconstruction of source
footprints, existing copper, board rules, keepouts or schematic are made.
The matching project, schematic, rules and library tables must remain
byte-identical. Existing native fill stays as archived in the input; scene
fill evidence is not copied into this candidate. Always run native refill,
DRC and schematic parity before considering acceptance.

#### Carry existing required planes through native routing

When the design requires reference or power planes, declare the exact
reviewed native zone UUID, net and layer in a `pcb-native-plane-intent/1`
file before preparing the board. For example, use a `planes` array with
objects containing `role` (`reference` or `power`), `net`, `layer`,
and `zone_uuid`. A missing authorized layer or zone is `null`; this
intentionally blocks the plane requirement rather than guessing a copper
outline. Do not convert an incomplete placement, unknown RF assembly or
track-only GND net into an assumed plane.

1. Start with a reviewed native board that already declares the zones.
   After native refill on an isolated copy, run `route --prepare
   --preserve-fill --plane-intent planes.json`. Preparation fails without
   the required exact stored zone fill. If the intent is not yet satisfied,
   stop this plane-dependent routing stage, record what is missing, and
   request the applicable electrical/mechanical design decision or approved
   native zone. The checker never creates copper.
2. Keep the declared plane nets protected in the Freerouting intent. Use
   protected layers or the existing explicitly supported regional power
   reservations as applicable; don't bypass DSN via or layer constraints.
   The required-plane declaration travels in the prepared snapshot. Batch
   routing checks it before running the router and rejects any change or
   removal of a declared plane definition. An explicit conflicting intent
   cannot change the carried scope. Its result still requires native review.
3. With source-backed export, repeat `--preserve-native-fill` (matching
   preparation) and retain the carried plane intent. Native writeback again
   checks the required zones against the original source and appends only
   the routing delta. Refill the new native candidate and run
   `kicad-scene plane-intent-check CANDIDATE/board.kicad_pcb --intent
   planes.json` beside native DRC and schematic parity. A missing/mismatched
   UUID or absent/undecodable stored fill makes the plane check nonzero.
   The checker verifies presence, not fill freshness, local coverage,
   plane continuity or RF qualifications: retain native refill evidence
   and separately run `return-path-review` over selected spans.

A standalone JSON verifier may report stale for a representation-only
difference (for example native floating zero vs JSON integer zero). Never
edit the recorded fingerprint or overwrite native source rules to clear that
status. If the recorded constraint identity cannot be reproduced against
the exact native source, stop and re-prepare. Native review must report
opens and changes relative to native baseline findings, not a routine
waiver for inherited errors.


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

## Required complete PCB delivery (M6 candidate)

A routed PCB is not a complete design. After internal M5, complete these
steps without asking the human to supervise routine generation:

1. Serialize the accepted, filled PCB and matching editable KiCad project,
   including every child sheet, local library, 3D model and fill sidecar.
   Verify strict ERC, parity, DRC/current zones on this exact native revision.
2. Solve DC PDN on that same filled board. Prepare the actual intent at
   `simulation/pdn/intent.json` in the project root, using physical source
   and return/load terminals, justified currents and voltage-drop budgets,
   stackup and mesh convergence criteria. See [PDN](../../../docs/PDN.md).
   Inspect qualified fresh results and voltage drop/current density; fix any
   material issue and repeat affected checks. Do not fabricate inputs for a
   board with no applicable DC scenario: document the blocker and obtain a
   scope decision, rather than claiming a completed solve.
3. Generate actual KiCad 3D renders of both sides, all schematic sheets and
   all PCB copper views; inspect missing model warnings, assembly and access.
   Full renders require KiCad 10 CLI and `rsvg-convert` or `cairosvg`. Select
   the native PCB verification and 3D rendering capability in setup, or use
   an existing installation. KiCad remains optional for standalone analysis.
4. Generate the final self-contained review HTML only after PDN and renders;
   inspect its schematic, placement, routing, PDN, 3D and verification stages.
   Present the editable native project, PDN evidence, renders and HTML together
   for M6 approval. Missing evidence means incomplete delivery.

For an existing `new` workspace with accepted native files in `source/`,
create `scene-project.json` in the project root (use the actual native stem):

```json
{
  "schema": "kicad-scene-project/1",
  "id": "my-board",
  "native_stem": "my-board",
  "source": "source",
  "builder": {"type": "native"},
  "pdn": "simulation/pdn/intent.json"
}
```

Keep native files and referenced local libraries self-contained in `source/`;
use the approved native manufacturing selection and dataset. Do not switch
an existing reproducible builder without reason. From the workspace root:

```sh
kicad-scene generate delivery --force
```

If the accepted fill and DRC used explicit manufacturing options, repeat the
same `--manufacturer`, `--profile`, `--stackup` and `--dataset` flags for
`generate delivery`; do not change approved rules to clear a stale-fill
finding. Use `--kicad-cli` and `--rasterizer` when needed. The command
builds a separate `build/` directory, runs strict verification, PDN, full
renders and review export, in that order. Native serialization must precede
PDN and rendering because they use the final native board. It does not
silently reroute a native-copy project. Failed stages produce a nonzero exit
and diagnostic `build/generation.json`. A diagnostic preview is not acceptance.

| Deliverable | Path (default build directory) |
| --- | --- |
| Editable native KiCad project | `build/project/<stem>.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, child sheets and libraries |
| Strict final checks | `build/verification/delivery-*.json` |
| PDN intent and results | `build/project/simulation/pdn/` |
| Native top and bottom 3D | `build/render/pcb-top-3d.png`, `pcb-bottom-3d.png` |
| Native plots and render manifest | `build/render/` |
| Review HTML (single offline file) | `build/project/<stem>.review.html` |
| Stage outcomes | `build/generation.json` |

Retain essential evidence and hashes in tracked `docs/` and commit coherent
source revisions. The command does not replace engineering review, generate
all manufacturing exports, or grant human approval. Use quick `generate all`
or `viewer` only for intermediate or diagnostic review.
