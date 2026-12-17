# Atomic direction-aware BGA handoff

`kicad-scene escape-handoff` is an opt-in native **local rejoin** after a routed trunk exists. It does not route an entire net, select via technology, generate a return plane, change the default router, or replace native electrical/clearance verification.

The request is a JSON object with schema `pcb-escape-handoff/1`:

- `source_sha256`: digest of the exact modern native PCB before editing.
- `layer`: existing copper layer of the tracks to negotiate.
- `window_mm`: explicit polygon of board-coordinate XY points authorizing local edits. Every replaced copper segment must lie entirely inside the window. The diagonal of the bounding rectangle must be at most 35 mm.
- `protected_regions`: explicit array of `{"id": "intent name", "layers": ["In2.Cu"], "polygon_mm": [[x,y], ...]}` records. Supply `[]` only where no conductive zone exists. Each region applies only to its listed layers; an adjacent reference plane is not projected onto the signal layer by default. Native track keepouts and conductive-zone outlines on the edited layer are also obstacles. This conservative implementation will not edit a route crossing such an outline.
- `members`: between two and eight rows `{"net": "exact native net name", "anchor_via": "native UUID", "movable_tracks": ["ordered native segment UUID", "..."], "continuation_track": "native fixed segment UUID"}`. Use one distinct routed net per row. Each row describes a connected constant-width octilinear chain from its existing via, along the movable straight segments, to the fixed continuation. The caller supplies identity and authorization, **not coordinates or waypoints for the replacement**.

The tool derives cardinal/45-degree join sites from the existing track vertices and from exact intersections with the current segments. It seeks shorter, direction-consistent geometry over the entire declared group, screens actual native copper and geometric constraints, and preserves the prior same-net contact area. It only considers local two-leg alternatives, with hard bounded option/state budgets; failure does not imply the board is unroutable. The PCB and native project/rule files are digest-bound. Unknown conditional minimum/maximum dimensions contribute conservative bounds where supported. New shorter fragments and rejoin turns are scored on the complete local centerline, including the first turn onto the fixed continuation.

```sh
# Report only
kicad-scene escape-handoff original/probe.kicad_pcb --spec intent.json
# Optional scratch board, original basename with identical native project/rules beside it
kicad-scene escape-handoff original/probe.kicad_pcb --spec intent.json \
  --candidate scratch/probe.kicad_pcb -o handoff.json
```

`proposed-local-handoff` means the complete geometry passed local checks; `already-coherent` means a complete existing solution did not need shortening. Both exit 0, but the latter emits no board. `blocked` and `search_exhausted` exit 1 and emit no board or partial group. Invalid input exits 2. Candidate publication is exclusive, only after validated whole-group bytes are available; unmodified native byte spans, fixed routes, zone records, stackup and vias are kept. No board is overwritten. Re-run native all-severity DRC, exact terminal connectivity, and schematic parity when supported. Run refill/plane/return checks on the exact accepted native revision with actual fabricator and interface input. The handoff always reports reference geometry `not_evaluated`; it is not a return-current, mask-web, fabrication or SI test.

### Scratch publication and interruption

Use fresh output names in existing directories on filesystems that support
same-directory hard links. Keep the scratch directories under your control;
do not replace or rename outputs or directories while the command is running.
With both `--candidate` and `-o`, both complete files are staged and flushed
before either final name is created. The report is published first. Any report
staging or publication failure prevents candidate publication. If publishing
the candidate loses a no-overwrite race, the command retracts its own report
when possible and leaves the competing file intact.

These are two filesystem operations, not a single atomic filesystem
transaction. A hard interruption between them can leave a complete report
without a matching board, or leave hidden staging files. A successful
candidate link can be visible even if an interruption prevents the process
from returning success. A power failure is not guaranteed to preserve either
directory entry. Check that both final files exist and that the PCB matches
the report's `candidate_sha256` before treating the pair as a published
candidate. A blocked/search-exhausted report needs no PCB.

This stage currently handles only one editing layer per group, modern UUID-bearing native segments, fixed vias and continuation tracks, and no width changes, arcs, arbitrary branch rewriting, or movable native group membership.

A shorter, connected and DRC-unchanged route can still violate timing or matching intent. This stage does not infer an impedance target, clock/address/data timing relationships, target electrical length, permissible group skew, or a physical fabrication tolerance from a route shape. Use a separate explicit length/match/tuning guard whenever the interface requires one. Do not claim an engineering pass from a local geometric proposal.
