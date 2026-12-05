# PCB foundation: design intent, stackup, placement and routing

Read before committing to component placement or a stackup. See [sources](sources.md) F1, F2, S1, P1 and applicable device notes.

## Design intent is a prerequisite

For each functional block identify source/load, actual pins, operating modes, current and voltage, edge rates or spectrum, noise tolerance, return-current path, common-mode behavior and mechanical constraints. Classify nets by behavior, not name or clock rate alone: supply/return, switched high di/dt, high dv/dt, single-ended digital, differential, RF, antenna, clock, high-impedance, low-level analog, sense, reference, external cable or isolation. A net can belong to several classes.

Maintain an engineering constraint table: scope (net/pin/group/layer/region), quantity, value/unit, tolerance, source/revision, mandatory vs recommendation vs calculated vs heuristic, verification method, evidence/status. Explicitly mark unknowns. Obtain fabrication layer stack, dielectric properties vs frequency, copper thickness, plating, mask, trace/space and drill/annulus limits, aspect ratio, registration and impedance tolerances. Do not infer controlled impedance from a nominal board thickness.

## Stackup and references

- Plan reference planes and escape/routing layers before placement. Prefer a continuous adjacent ground reference for fast signals; on a typical four-layer board a solid inner GND below top signal is a useful starting point, not a universal stackup. Preserve reference continuity for signals on every layer, including bottom signals.
- Choose signal/reference separation based on field confinement, impedance, layer count, manufacturability, loss and routing density. A signal layer between two planes has a different impedance and field distribution than microstrip. Avoid broadside crosstalk on adjacent signal layers without a reference plane.
- Calculate width/gap from the actual stackup, copper/mask and target; use fabricator-controlled impedance or a suitable solver. Account for dielectric dispersion, etch and tolerance where material. Record electrical propagation delay by layer, not only length.
- Fast edges return predominantly near their signal path on the adjacent reference structure; low-frequency return distribution depends more on resistance. Trace crossing a split, cutout, plane edge, antipad cluster or poorly bonded reference can force a return detour. Never assume a GND polygon is electrically continuous: check filled copper and connections.
- Prefer functional partitioning over arbitrary AGND/DGND splits. Follow converter/device grounding requirements and ensure no crossing of genuine isolation or split domains. When changing reference planes, provide a nearby low-inductance return path appropriate to the two references (ground stitching for common ground; appropriately designed reference-transfer network for unlike references if unavoidable). Do not short independent grounds.
- Ground copper may need removal under antenna radiation regions, sensitive amplifier summing nodes, isolation barriers or device-specified areas. These intentional exceptions require source and scope. Otherwise avoid unconnected islands and narrow necks; consider plane slots introduced by via antipads and thermal reliefs.

## Placement sequence

1. Complete the [manual mechanical placement gate](../../../kicad-layout/references/placement/mechanical.md): approved outline, manually positioned mounting holes and connectors, physical mating/access datums, height/edge constraints, antenna keepout, chassis contacts and safety isolation. Freeze the approved anchors.
2. Place protection and filters according to current-flow order around locked connectors. Keep dirty external paths away from protected internal circuits.
3. Place critical ICs with orientation optimized for escape, power pins, return path, matching/filter network and sensitive nodes. Reserve space for actual routing, assembly, test and thermal dissipation.
4. Place critical passives against the specific pads, not merely close to the body: bypass pin pair, RF matching, switch-loop capacitor, oscillator, feedback, termination, reference and sense components.
5. Place functional clusters so noisy and sensitive current loops do not share impedance or couple unnecessarily. Avoid digital/switching copper under susceptible blocks; preserve return continuity.
6. Reserve channels and breakout for controlled-impedance pairs, timing groups, power and reference vias. Consider full courtyard, connector insertion, fastener/metal clearances, component height and assembly access.
7. Review both board sides, layers, actual pad relationships and routes. Use kicad-scene nearest/distance/space/probe for supported geometry; candidate geometry alone is not engineering approval.

## Routing order and copper

Route critical RF, clocks, timing-critical buses and sensitive nodes according to their real priorities, together with required power/ground paths. Plan BGA escapes and fanout early; preserve reference planes. Route high-current loops using verified conductor capacity and return geometry. General routing follows. Do not use autorouting as a substitute for signal topology or return-path review.

Prefer smooth transitions, stable width/gap and minimal discontinuities on controlled lines; use bends appropriate to electrical dimensions and process. A 90-degree bend is not automatically a failure, and 45-degree bends are not sufficient to guarantee SI. When the project fixes a 45 degree drafting convention, follow it; the angle alone remains a style choice, not an electrical guarantee. Avoid unnecessary stubs, test pads or abrupt neckdowns; where required, bound length and model discontinuities. Keep spacing based on allowable coupling, trace geometry, reference distance and parallel run length, not a fixed width multiple. Avoid excessive serpentine coupling; preserve timing and routing symmetry.

Fill zones before final checks. Verify intended net/layer, actual filled continuity, islands, thermal relief, edge clearances and copper balance. Plane neckdowns and antipad arrays can degrade power/return even with connectivity intact. Do not use copper fill as a cosmetic substitute for a return path.

## Evidence and gate

Use the actual native layout and project rules, including filled zones, to establish topology and connectivity. Scene geometry is useful for distances, extents, pad/track/via relationships, placement alternatives and changes; do not infer current density, electrical length, continuous fill or electromagnetic behavior from bounding boxes. Existing engine has explicit gaps in connectivity and zone-fill analysis. Native KiCad verifies applicable connectivity and geometric fabrication rules, not SI/PI/EMC.

Before routing: mechanical placement approved and frozen, constraints sourced or explicitly open, critical clusters and reference plan reviewed. Before release: fill and native checks complete; scene regression review; relevant simulations/calculations and mechanical review recorded; unresolved conditions remain visible.
