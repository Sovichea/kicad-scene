# New schematic and PCB design

Prerequisites: documented engineering requirements, verified component
datasheets and package drawings, compatible source checkout with Node, trusted
catalog, Python tool and intended fabrication profile. Discover with
`kicad-scene capabilities --repo /path/to/kicad-scene --format json`.
The Python wheel alone does not supply the JavaScript authoring APIs.

1. Establish electrical intent: power tree, interfaces, exact MPNs, pin map,
   required connections and no-connects. Load schematic and relevant specialists.
2. Retrieve actual symbols and footprints (see [components](components.md)).
   Use the checkout's `packages/authoring/README.md` and `schematic.mjs` API.
   Compose recognizable blocks and short orthogonal local wires, inspect
   rendered sheets and validate serialized connectivity. Do not substitute
   a similarly named footprint without verifying the pin map and land pattern.
3. Run `kicad-scene erc project.kicad_sch --strict` and
   `kicad-scene netlist project.kicad_sch --strict -o netlist.json`.
   Resolve findings before layout.
4. Select appropriate manufacturing profile and stackup; confirm layers,
   weights and process. Complete the
   [manual mechanical placement gate](../../kicad-layout/references/placement/mechanical.md).
   Obtain manually specified, approved connector and mounting-hole poses,
   physical mating/access datums and mounting pattern. Present a dimensioned
   proposal if approval is needed. Freeze approved anchors, record
   mechanical keepouts and do not invent missing positions.
5. Place engineering-critical clusters around the anchors and authorize
   only bounded flexible-part optimization. Plan loops, decoupling,
   reference planes and protected regions. Use the checkout's
   `packages/authoring/pcb.mjs` Board API to compose a pcb-geometry/1 board.
   Retain complete selected native footprint definitions and hashes.
6. Resolve effective constraints, verify schematic-to-PCB parity and
   mechanical anchor poses, then route with explicit intent (see
   [routing](routing.md)). Preserve the anchors in every candidate and
   use the same profile for final DRC.
7. Follow [delivery](delivery.md), including final serialized-board checks.

## Design-stage acceptance gates

Use the [engineering execution checklist](checklist.md) for the mandatory
stage-transition protocol and human milestone decisions. Stop after each
milestone review package; do not begin the next stage until the human
explicitly approves the identified revision. In particular, complete and
obtain approval of critical-path routing before general routing.

Complete one functional circuit or coherent block at a time. Do not proceed
to PCB placement until the schematic has been both electrically and visually
reviewed; do not start routing an unreviewed placement. The following gates
are required for new design and substantial redesign.

1. **Requirements and circuit intent:** record input/output ranges, required
   function, interface and power budgets, exact parts and pin mapping, and
   sources for numerical requirements. Check the circuit and calculate
   critical values before composing it. Preserve existing approved
   requirements on redesign; disclose any unresolved assumption.
2. **Schematic:** use recognizable circuit topology, short local orthogonal
   wires, aligned pins, readable references/values, power symbols and
   hierarchy where useful. Labels are for meaningful interfaces, not a
   substitute for drawing each local circuit. Render the actual sheet after
   each block; inspect the whole sheet and readable close-ups. Reject
   overlaps, ambiguous crossings, disconnected-looking local topology,
   clipped fields and unintelligible signal flow. Compare serialized
   netlist and no-connects against intent and pass strict ERC.
3. **Placement:** obtain and freeze the required mechanical anchor
   approval. Choose layer/plane roles and per-net electrical constraints
   first. Place functional clusters by real pin relationships, critical
   current-loop geometry, decoupling, signal/return paths, thermal and
   assembly needs. Inspect unrouted top/bottom views and targeted close-ups
   before routing. Reject arbitrary area-based grid packing, inaccessible
   escapes, unnecessary separation and orientation that forces avoidable
   crossings. Compare alternatives when a critical cluster is poor.
4. **Routing:** use the [incremental routing workflow](routing.md).
   Start with an audited unrouted baseline. Choose critical branches or
   atomic groups based on actual circuit intent and remaining ratsnest;
   specify justified per-net widths, allowed layers, via limits, protected
   copper and bounded search regions. Inspect each candidate's actual
   report and SVG before promoting it. Reject poor legal routes and
   reconsider local placement where authorized. Directly authored
   power polygons/critical geometry are allowed when independently checked
   for scope, connectivity and applicable electrical/physical constraints.
   Apply the [power-polygon policy](../../kicad-layout/references/routing/power-polygons.md);
   reject avoidable necks and irregular boundaries even when electrically legal;
   do not use them to bypass verification or substitute an unattended
   whole-board routing script. Preserve the reviewed parent and record the
   decision and why the next connection was selected. A checkpoint pass
   is not a final pass.
5. **Delivery:** after routing closure, fill actual planes and verify the
   final serialized native board and schematic with the same rules,
   connectivity, parity, current-zone and applicable group/reference
   checks. Inspect every sheet, individual copper layers, top/bottom
   assembly views and the actual 3D board where available. For a requested
   native demo export, native KiCad checks, actual Gerbers/drills and
   assembly exports are mandatory; if unavailable, keep it incomplete.
   Recheck all affected gates after any material design change.

Keep a compact design review record with stage, input revision/digest,
artifact paths, concrete observations (not just "looks good"), rejected
alternatives and rationale, acceptance or blocked status, and unresolved
checks. For routing, record each accepted checkpoint's parent/candidate
digests, selected net/group and terminals, report/review paths, delta
summary, and decision. Do not reconstruct a fictional review log after
batch routing. If a needed capability is unavailable or a bounded search
is exhausted, retain evidence and report the blocker instead of claiming
success. An agent cannot self-approve mechanical anchors or manufacture
readiness.

For a reproducible example, from the compatible checkout run:
```sh
node demo/buck-converter/source/generate-project.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/buck
kicad-scene erc outputs/buck/buck.kicad_sch --strict
kicad-scene parity outputs/buck/buck.kicad_sch --board outputs/buck/board.json --strict
```
The demo is a reference for the API and workflow, not a substitute for the
user's circuit design. The example explicitly authors geometry; it does not
prove arbitrary automatic placement or routing.
