# Functional clusters

## Engineering practice
Orient actual pins toward destinations, keep critical loops local and reserve escape channels.

## Board sizing and feasibility

Perform this assessment immediately after M2 approval, before committing
the board outline, mechanical anchors or production placement. Preliminary
dimensioned floorplans are proposals, not approved mechanical geometry.

### Outline authority and design objective

- **Unconstrained:** if no human-provided outline, enclosure limit or explicit
  size objective applies, the agent proposes the board size and shape.
  Start with a practical, generously routable envelope. Prefer ordinary
  assembly and fabrication over unnecessary density; enlarge or reshape the
  proposed outline as needed. Do not optimize for minimum area, utilization
  percentage or compactness at the expense of fanout, via drops, routing,
  electrical layout, mechanical access or assembly. Do not spread critical
  clusters simply because space is available; reserve space locally where
  needed. Avoid gratuitous area, but do not run a board-shrinking exercise.
- **Adjustable envelope:** distinguish a maximum envelope, target size or
  adjustable dimension from an exact fixed shape. Propose dimensions within
  the authorized range; ask for approval only where the requirement changes.
- **Fixed:** preserve the outline, cutouts, holes and mechanically constrained
  poses specified by an approved drawing (e.g. DXF) or explicit human
  requirement. Never silently enlarge it, alter anchor positions or change
  assembly/fabrication assumptions. If source geometry is not yet approved,
  present a dimensioned interpretation for confirmation.

### Early feasibility assessment

1. Reconcile the approved M2 netlist and BOM with exact selected physical
   footprints; include mechanical items, connectors, all passives and test
   points. Extract real courtyard polygons, pad geometry, component heights
   and applicable assembly/access envelopes. Use real geometry where
   available; identify missing data and uncertainty rather than inventing it.
2. Compute usable placement regions by side from actual outline/cutouts,
   edge offsets, mechanical anchors, keepouts and access constraints.
   Compare courtyard area demand to usable area per side. Avoid double
   counting overlapping exclusions; distinguish anchors already subtracted
   from demand. Treat this as a lower-bound screening test, not a universal
   utilization target or proof of fit. Account for local shape, dimensions
   and orientation; two-sided assembly does not double all usable area.
3. Sketch dimensioned SVG floorplans with actual footprints for every
   component, including critical clusters, representative fanout/via sites
   and inter-cluster corridors. Estimate local escape and bundle capacity
   using the actual trace/via/clearance rules and allowed layers. Include
   reference planes, power paths, assembly and connector access. Check the
   most restrictive regions rather than only global area.
4. Record whether the concept is estimated feasible, marginal or not
   feasible under the assessed assumptions, with numerical/visual evidence,
   headroom at bottlenecks, missing evidence and confidence. A successful
   preliminary estimate is not an M3 pass or guarantee of complete routing.
   Refine using the mandatory SVG-first procedure below.

### Resolve constraints with engineering alternatives

If the concept is marginal or fails, first improve flexible placement and
orientation without compromising electrical constraints. For unconstrained
size, increase the outline where needed rather than escalating technology
merely to preserve an arbitrary small board. For a constrained outline,
compare applicable alternatives based on the actual bottleneck:

- Resize/reshape within the authorized envelope, or propose an exact
  revised outline if the human can relax the limit.
- Use two-sided assembly where permitted; evaluate component heights,
  enclosure and connector clearance, underside access, through-hole
  interference, assembly sequence and cost.
- Add routing layers with a viable reference-plane/return strategy where
  routing capacity, rather than physical component fit, is limiting.
- Use a supported finer trace/via process or blind/buried/microvias only
  where pad escape or via congestion justifies it. Verify the proposed
  stackup, permitted layer pairs, drill/diameter, aspect ratios, lamination,
  assembly and reliability constraints against the intended fabricator.
  Do not assume availability or use smaller features merely to pass DRC.
- Consider different packages or electrical partitioning only when needed;
  identify the M1/M2 changes and reapproval these would require.

Evaluate one or more credible options, preferably multiple materially
different options when available; do not invent infeasible alternatives
to meet a quota. Present a compact comparison: outline/side assignment,
stackup and via technology, estimated fit and routing margins, electrical
and thermal implications, manufacturing/assembly complexity, cost impact
(qualitative if no quote), risks and required approvals. Attach preliminary
SVGs and measurements sufficient to explain the tradeoff. Recommend the
simplest suitable option and explain why. Clearly label any option whose
feasibility is not yet verified. If none is credible, state the limiting
constraint and propose the minimum change or next targeted investigation.

Do not report only a blocker and ask the human how to solve it. The agent
owns engineering option development and recommendation; the human owns
approval of changed requirements, mechanical geometry and unapproved
manufacturing compromises. Proceed with routine corrections inside the
authorized scope, but do not advance a failed gate. Keep the assessment and
accepted decisions with the M3 evidence.

## Mandatory SVG-first routing-aware placement

For new boards and substantial redesigns, use the following procedure
during G3. This is a physical, revisable placement plan, not a conceptual
block diagram. Use exact catalog footprints, native geometry and the
resolved manufacturing/stackup constraints. The agent decides poses;
the authoring and rendering engines provide the actual geometry.

1. **Establish constraints.** Start from approved mechanical anchors,
   outline, keepouts, layer/plane roles and net policy, following the
   feasibility assessment above. Inventory every
   physical component reference, including passives, protection parts,
   test points and mechanical footprints. Do not freeze flexible placement
   before establishing route space.
2. **Place and render all actual footprints.** Place critical clusters by
   actual pin relationships, following manufacturer layout topology when
   applicable. Propose flexible poses in the remaining space. Generate an
   SVG from the full candidate geometry using the compatible checkout's
   `Board`, `boardToScene` and `renderScene` interfaces, or equivalent
   actual-native-geometry rendering. Show board dimensions, each footprint's
   reference, pose, pads and courtyard, connectors, holes and keepouts.
   Include separate front/back views when populated. Use a common millimetre
   coordinate system for any planning overlays. A rectangle-only sketch,
   ratsnest-only image or SVG missing small components is not sufficient.
   Before freezing poses, discover physical bundles and compare actual
   pad order at both ends, including unrelated MCU/header signals. Apply the
   [connectivity groups policy](../routing/connectivity-groups.md): evaluate
   legal orientations and flexible schematic pin permutations, with
   reapproval for changes to approved pin maps/anchors. Retain the group
   inventory and crossing/escape plan with the SVG.
3. **Reserve physical escape space.** On plan overlays, identify pad exits
   or shared same-net branches, local decoupling loops, signal via landing
   sites, dedicated ground-pin vias (or justified local equivalent),
   return transition vias where needed, and realistic escape corridors for
   dense pin rows. Via sites must account for actual diameter, drill,
   annular ring, pad/trace/other-via clearance and affected layers. Keep
   adjacent passives clear of necessary breakout areas while preserving
   short electrically critical paths. Prohibit via-in-pad unless the chosen
   fabrication/assembly process allows it.
4. **Reserve routing space.** Draw approximate layer-specific corridors
   for critical groups and ordinary inter-cluster bundles, including
   current-sized power trunks, differential geometry and continuous
   reference/return regions. Show estimated flow direction and crossings.
   These are non-copper planning annotations; distinguish them clearly
   from committed copper. Allocate shared space once per layer, not
   independently to each competing bundle. Use cluster close-ups for
   dense escapes rather than crowding the board overview.
5. **Check feasibility.** At every obvious bottleneck compare the demand
   from distinct required paths with usable channel width after real pad,
   courtyard where applicable, copper, edge and keepout constraints.
   For parallel traces of equal width `w` and spacing `s`, `n*w+(n-1)*s`
   is a lower-bound bundle width before boundary clearance, via obstacles,
   turns and additional margin. Use the actual netclass dimensions,
   differential pair spacing and appropriate layer availability for mixed
   bundles. Check via landing/approach space separately. A positive width
   budget is necessary but does not prove routability. Keep a concise
   table of bottleneck, layer, demand, usable width/area and correction.
   For simple uncongested regions, a concrete visual/geometric observation
   suffices; no exhaustive per-pad report is needed.
6. **Revise before committing placement.** Open the actual SVG overview
   and relevant cluster/escape close-ups. If a via drop, critical loop
   or shared corridor is blocked, move/rotate flexible components or
   reallocate legal layers, then regenerate the plan. Consider an alternate
   critical-cluster arrangement when needed. Do not optimize for minimum
   board area at the expense of routing. Expand an unconstrained proposed
   outline when useful, before approval. If the approved outline or
   manufacturing rules prevent a legal arrangement, develop and compare
   alternatives as above and seek the necessary revision approval rather
   than silently changing constraints or merely reporting a blocker.
7. **Freeze the unrouted candidate.** Reconcile all references and poses
   with the final SVG and preserve the plan, overlays, constraint fingerprint,
   bottleneck evidence and candidate digest with M3. Verify placement audit
   and parity. Planning is not approval to route: no production copper
   until explicit M3 approval. Any geometric feasibility probes or
   illustrative escape paths used during planning remain diagnostic,
   separate from the production candidate and are not accepted routes.

During routing, compare repeated failures with this plan. Identify whether
the issue is a blocked pad, missing via site, insufficient corridor,
protected reference or router limitation. If placement is the problem,
propose a revised plan and reopen affected human milestones before
promoting new placement or dependent routes.

## Inspection and acceptance
Compare pad paths with scene distance/zoom/probe and native geometry. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Body-center proximity does not minimize loop impedance. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [F](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
- [P](https://www.analog.com/en/resources/app-notes/an-136.html)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
