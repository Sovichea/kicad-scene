---
name: kicad-layout
description: Plan and review PCB stackup, component placement, copper routing, reference planes, fanout, vias and autorouting; use for actual KiCad board geometry and physical placement changes.
---

# kicad-layout


Use applicable exact manufacturer subsystem PCB references from `docs/schematic-references.json`: preserve relative footprint positions/orientations and critical trace/via/return geometry. Reassess every material deviation for the actual package, stackup, electrical and mechanical constraints. See [manufacturer-led composition](../../docs/SCHEMATIC-REFERENCES.md).

## Workflow

Use actual host subagents whenever possible for reference layout research,
mechanical/stackup studies, independent functional-cluster placement, escape and
routing candidates, critical-path checks and verification. Work on immutable
baselines with isolated candidates; never allow concurrent writes to a shared
PCB. The lead coordinates shared layers, corridors, anchors and return paths,
integrates changes and verifies global connectivity/DRC. Preserve approval gates. See
[parallel engineering execution](../../docs/AGENT-PARALLEL.md).

Classify signals and current loops before choosing layers. Complete the
[manual mechanical placement gate](references/placement/mechanical.md)
before automatic placement or routing: all connectors and mounting holes
have approved manual poses, physical alignment datums and keepouts.
An agent may propose alternatives for review, not approve them. Freeze
anchors before placing engineering-critical and flexible components. Establish reference and critical topology, orient by actual pins and reserve escape/return paths. Route high-priority structures before general routing; refill copper and verify both board sides. Use scene nearest/distance/space/probe for supported geometry, never as a replacement for connectivity or field analysis.

For new designs, review the initial
[reference research](../kicad-schematic/references/architecture/reference-designs.md)
before physical planning. Reassess the provisional outline and arrangement
against exact footprints and the approved mechanical constraints. For nontrivial
functional blocks, search real PCB examples with
`kicad-scene catalog reference search "interface package" --limit 5` and
retrieve matching `board`, `patterns`, `placement`, `routing` or `metrics`
records (see `.kicad-scene/CATALOGS.md`). Review topology, source revision and
license, local pattern geometry, stackup and via technology before proposing
placement and critical routing. Record applicability or no suitable match.
Use the target's exact pad geometry and constraints, not copied source poses
or copper. Reference evidence does not replace target verification.

Start with [kicad-scene](../kicad-scene/SKILL.md) and the relevant installed guide. Existing native files are the authority for imported projects; authored intent and exact catalog definitions are authoritative during new design. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run applicable standalone ERC/DRC/parity, including physical connectivity. Native KiCad is optional independent validation; record unavailable or not-run checks separately. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

For new designs and substantial redesigns, execute the mandatory
[SVG-first routing-aware placement procedure](references/placement/functional-clusters.md)
before M3. Immediately after M2 approval, follow its board-sizing and
feasibility policy: propose a comfortably routable outline if unconstrained,
or evaluate the fixed envelope using real courtyard and routing demand.
Present recommended, evaluated alternatives for inadequate constraints,
including assembly-side, stackup and via-process changes where justified;
obtain approval before committing those changes. Render every actual
footprint and reserve real escape, via-drop
and layer-specific corridor space; inspect bottleneck capacity and revise
placement before routing. A clean placement audit alone is insufficient.

Before placement, verify the approved [PCB technology baseline](../kicad-scene/references/pcb-baseline.md):
package policy, assembly sides, general and minimum widths/clearances, via
geometry/types, layer count/roles and physical stackup. Do not substitute
engine defaults or fabrication minima. Propose and obtain approval for
material deviations before committing them.

Use the verified native schematic/project net classes from
[the net class policy](../kicad-schematic/references/schematic/net-classes.md)
for corridor, fanout, via and track sizing. Class membership alone does
not identify a physical routing bundle. Verify effective per-net nominal
properties separately from hard minima, and preserve native/standalone
rule parity. Explicitly address unsupported class assignments or resolution
before production routing.

For routed work, resolve constraints first, keep the bundle fingerprint with the authored board, and reject a stale bundle before placement or routing. Verify that candidate track widths, via diameter/drill/ring and clearance match final DRC. Use `fill` with the same manufacturer profile and `--require-current-zones` for the final artifact. Export complete native footprints and symbols; native library mismatch warnings indicate an export defect, not an acceptable placeholder.

For PCB design, use Freerouting as the default general-routing backend after internal M4 acceptance, with `pcb-route-board/1` intent and protected critical copper. Author and independently verify critical paths first, or explicitly opt in to experimental `kicad-scene route --backend bounded --checkpoint` transactions for scoped branches or groups. Inspect the actual candidate and reports, preserve immutable parents, and correct rejected routes. Do not silently fall back to bounded routing. Use separate `fill` and strict final verification. See [docs/ROUTING.md](../../docs/ROUTING.md).

## Silkscreen and connector legends

Align each pin legend with its actual terminal and use an unambiguous net,
function or polarity label. Keep pin legends in one visually coherent row
(or follow the connector geometry), outside the installed body and readable
from the intended service direction. Put port-level voltage/current ratings
and descriptions in separate free board space; do not interleave them with
individual pin legends or let adjacent text imply the wrong terminal.
Inspect the actual silkscreen at board and connector scale, including
footprint outlines, reference designators and installed-body visibility.
DRC clearance alone does not establish readable or unambiguous labeling.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### stackup

- [adjacent signal layers](references/stackup/adjacent-signal-layers.md)
- [controlled impedance](references/stackup/controlled-impedance.md)
- [dielectrics](references/stackup/dielectrics.md)
- [layer planning](references/stackup/layer-planning.md)
- [plane continuity](references/stackup/plane-continuity.md)
- [power planes](references/stackup/power-planes.md)
- [stackup manufacturing](references/stackup/stackup-manufacturing.md)
- [two layer](references/stackup/two-layer.md)

### placement

- [analog placement](references/placement/analog-placement.md)
- [assembly access](references/placement/assembly-access.md)
- [bga fanout](references/placement/bga-fanout.md)
- [connector protection](references/placement/connector-protection.md)
- [decoupling placement](references/placement/decoupling-placement.md)
- [functional clusters](references/placement/functional-clusters.md)
- [mechanical](references/placement/mechanical.md)
- [rf placement](references/placement/rf-placement.md)
- [switching placement](references/placement/switching-placement.md)
- [thermal placement](references/placement/thermal-placement.md)

### routing

- [mandatory physical acceptance](references/routing/physical-acceptance.md)

- [autorouting](references/routing/autorouting.md)
- [bends](references/routing/bends.md)
- [copper pours](references/routing/copper-pours.md)
- [power polygons](references/routing/power-polygons.md)
- [critical order](references/routing/critical-order.md)
- [fanout](references/routing/fanout.md)
- [return routing](references/routing/return-routing.md)
- [routing density](references/routing/routing-density.md)
- [stubs](references/routing/stubs.md)
- [tuning](references/routing/tuning.md)
- [width transitions](references/routing/width-transitions.md)

### vias

- [differential via transitions](references/vias/differential-via-transitions.md)
- [fundamentals](references/vias/fundamentals.md)
- [ground stitching](references/vias/ground-stitching.md)
- [return current vias](references/vias/return-current-vias.md)
- [rf via fences](references/vias/rf-via-fences.md)
- [signal vias](references/vias/signal-vias.md)
- [via in pad and microvias](references/vias/via-in-pad-and-microvias.md)
- [via stubs and backdrilling](references/vias/via-stubs-and-backdrilling.md)

## Connectivity-aware group routing

For new design and substantial redesign use the
[connectivity groups policy](references/routing/connectivity-groups.md).
Discover physical bundles from actual pad endpoints, resolve avoidable
crossings through permitted poses or approved flexible schematic pin maps,
reserve shared corridors before M3, and route each compatible bundle as
a coordinated unit, including ordinary GPIOs without timing constraints.

## Bounded routing and optional optimizer intent

For production routing use `kicad-scene guide routing`. When relevant, load [kicad-optimizer](../kicad-optimizer/SKILL.md) for supported operations. Floorplan coherent sheet groups around approved manual anchors; distinguish immutable mechanical, engineer-constrained critical and explicitly flexible parts. Never move connectors or mounting holes during optimization or congestion recovery. Compare every accepted candidate to the approved anchor manifest. Reserve legal pad escapes and via sites before placing flexible passives. Use pad-axis alignment and non-production geometric feasibility probes to assess placement; do not promote trial copper or begin production routing before M3 approval. For the established four-layer policy, give F.Cu and B.Cu equal base costs, penalize In2.Cu, and protect In1.Cu; change layer permissions only with explicit project-specific authorization. Evaluate permitted layers jointly rather than exhaust top routing first. Negotiate local rip-up or displacement of authorized blockers, rebuild every affected connection, and compare against the immutable baseline. Follow the [power copper policy](references/routing/power-polygons.md): co-design shaped source/load power polygons at M3 as the first choice; use native uniform tracks only where measured free space is sufficient and reasonably uniform. Trial directly authored polygon copper after a failed power-track search before escalating requirements or placement. If the tool cannot generate or validate it, report the capability gap and keep the gate incomplete. Combine both where appropriate; choose geometry from current topology and real routing space. Preserve a useful cross-section along open corridors; use the widest practical pad escape and introduce only purposeful constrictions. Reject avoidable necks and irregular boundaries even when electrically legal. Do not substitute unrestricted power pours for an engineered source-to-load path. Review actual filled copper and qualify electrical/thermal performance separately. Geometry acceptance never establishes electrical or manufacturing acceptance.

### Mandatory simultaneous fanout gate

Before M3, co-design all dense pad escapes with critical topology, nearby placement and fabrication. Verify combined physical copper with `fanout-audit` and current SVG/JSON. Use inward, outward, mixed, tangential, direct or plane escape as appropriate. Revalidate after each critical group and actual zone fill; M4 must preserve deferred capacity. See [fanout](references/routing/fanout.md).
