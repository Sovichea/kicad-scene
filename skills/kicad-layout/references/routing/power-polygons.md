# Intentional power copper geometry

## Engineering practice

Design supply paths as intentional current-carrying copper, following exact manufacturer layout recommendations where applicable. Use polygon-first planning for distribution, branching, broad or variable-width regions and high-current geometry. Treat the calculated minimum conducting width as a lower bound, not the target width. Exploit beneficial available copper to lower resistance and loop impedance, improve current spreading and thermal conduction, subject to required clearances, controlled-impedance structures, reference planes, switching-node constraints, assembly and reserved signal corridors. A uniform wide track is acceptable only where sufficient reasonably uniform space exists for the required current-carrying cross-section and a polygon offers no meaningful improvement. Do not convert a good wide track to a polygon merely because the net is a power net. Establish source and load terminals, operating scenarios, shared trunk and branch currents, return paths, copper thickness, voltage-drop budgets and thermal requirements before selecting geometry.

### Choose representation by electrical role

For supply and return distribution, first inspect the actual source/load pads,
current paths and free copper envelope. **Prefer intentionally shaped polygons
for shared trunks, branching distribution and irregular or high-current
paths. Prefer a short, adequately sized trace for local decoupling when it
provides a direct, low-inductance loop with a nearby ground return.** A net
being power is not sufficient reason to replace a good decoupling trace.
Where a trace has a uniform corridor, it is also a valid supply segment.
For any new polygon, name the electrical or layout benefit that justifies it.

- Before M3, co-design the power polygon and pad/decoupler access with
  critical topology, neighboring escapes and reference/return copper.
  Reserve actual polygon geometry and clearance in the combined witness.
  Do not require a power pad to reach an arbitrary nominal-width track
  corridor before connecting to its real local supply network.
- Start with the widest practical pad contact; use simple tapered or
  chamfered edges through irregular space and expand into available copper.
  Determine cross-section from current, voltage drop, thermal and dynamic
  PDN needs. Nominal netclass track width is a routing preference, not a
  universal polygon width constraint. Hard fabrication minima and explicit
  electrical width/cross-section requirements still bind.
- If a uniform track or neckdown-to-trunk search fails, inspect and trial a
  directly authored source-to-load polygon on a disposable candidate before
  requesting smaller vias, narrower rules, moved components or another
  router. A failed track-only search does not prove power copper cannot fit.
  If the polygon also fails, show the human measured obstructions, tested
  alternatives and outstanding electrical requirements.
- The automatic planner may not generate or fully verify variable-width
  polygon paths. Use supported authored geometry, current fill and
  independent checks. If representation, materialization or verification is
  unsupported, report a capability blocker and keep the gate incomplete.
  Never silently substitute a uniform track, accept an outline as connected
  copper, or fabricate a pass.
- Record the chosen polygon/track/hybrid representation, exact source/load
  pad IDs, layer, current/return assumptions, minimum conducting cross-section
  and the justification for a track-only path. Retain a dimensioned local
  view of free space and actual or disposable-filled copper. Prove real
  same-net filled connectivity rather than inferring contact from proximity.

Device-specific RF, impedance, switching-node, Kelvin and sense requirements
take precedence over indiscriminate copper expansion. Preserve critical loops,
reference continuity, thermal and solderability constraints.

### Route critical paths and reserve power before general signals

Co-design and reserve power corridors during M3 critical-path planning.
During M4, after establishing required critical paths (including their decoupling,
dedicated return vias, reference copper and signal corridors), author
source-to-load copper directly from electrical topology and actual free space.
Use the chosen mix of shaped polygons, adequate-width traces and verified
transitions; do not convert direct decoupling joins for visual uniformity. Do this before general GPIO routing, not by pouring residual
space after ordinary routes have been completed. Use a simple coherent
boundary, appropriate current-sized branches and generous cross-section.
Remove tracks completely replaced by conducting polygon copper after an
independent refill/connectivity check. Retain only necessary pad access,
transitions and genuinely useful track-only paths; same-net overlapping
copper is not extra thickness or conductivity.

At the internal M4 gate record the planned polygon outlines, actual native
filled geometry and source/load transitions. Reserve the conducting region
and the applicable clearance on each affected layer against unrelated
ordinary signal tracks, pads and via annuli/antipads. Consider every layer
spanned by a via, not just the layer on which its track runs. Preserve the
already-planned dedicated GND drops, intentional thermal arrays, critical
routes and reference/return requirements. Routing constraints must encode
the real reservation (including via placement) in the chosen backend; if
it cannot do so, bound the delegated task and reject any violating result
with an independent geometry/fill check. Do not mistake a locked zone
outline, a fixed track skeleton or native DRC success for preserved copper.

For Freerouting, prepare a verified native snapshot with stored fill and
explicitly list the authored shared-layer region IDs in
`reserve_power_regions` alongside protected nets. This keeps local track
clearance and prevents signal via antipads from cutting the power region.
An intentionally allocated dedicated power layer with minimal routing is
a separate design choice. Verify its feed and load vias, clearance and
continuity; do not treat incidental shared-layer pour as a plane.

First attempt ordinary GPIO routing around accepted power regions. When a
genuine bottleneck remains, compare alternate escape positions, layers,
corridors and negotiable ordinary copper before modifying power. The agent
may locally revise the polygon when needed, preserving useful cross-section,
return/reference geometry and current delivery. Record the obstructing
geometry, rejected alternatives, changed region and rationale; refill and
reaccept the affected critical power path before proceeding. No silent
notches or perforations caused by arbitrary GPIO vias. Avoid treating all
power geometry as permanently immutable: deliberate local negotiation is
allowed, but ordinary routes do not silently define power shape.

### Select copper representation from the path

- Prefer deliberate polygons for irregular or broad free-space envelopes, multiple loads, variable cross-sections, spreading current and thermal copper where appropriate.
- Use native wide tracks for simple, continuous corridors with adequate and reasonably uniform width, including long or high-current trunks when justified. Use orderly bends and avoid unnecessary narrowing. A wide track is not inherently inferior to a polygon with an equivalent conducting cross-section.
- Combine tracks and polygons when a uniform trunk feeds local distribution regions or pad access requires a short transition. Verify overlap/contact, transition cross-section, clearance and actual filled geometry.
- Size every segment from aggregate downstream current, permitted voltage drop, copper thickness, temperature rise, operating conditions and applicable fabrication constraints. Check bottlenecks, pad connections and via capacity regardless of representation.
- Preserve ground-reference continuity, critical loop geometry and signal corridors. In particular, do not enlarge a switching node simply because polygons are preferred.
- Do not require a polygon solely because a net is classified as power, or reject a suitable track solely because of high current or length.

### Preferred geometry

- Maintain an adequate, reasonably consistent conducting cross-section along unobstructed current paths. Permission to use nonuniform widths is not a reason to introduce necks.
- Prefer simple, coherent boundaries using horizontal, vertical and 45-degree edges for ordinary power routing. Preserve required native pad geometry and justified component-specific geometry.
- Use the widest practical pad connection consistent with clearance, solderability, thermal balance and electrical requirements. Expand promptly after a genuinely constrained pad escape.
- Size shared trunks for aggregate downstream current and branches for their applicable loads. Reduce cross-section deliberately when current demand decreases rather than repeatedly narrowing and expanding a continuous trunk.
- Use available routing space intelligently: inspect the actual free envelope around every supply trunk, branch and transition. Widen into unused adjacent space where this improves the current path, rather than stopping at a merely adequate calculated width. Prefer simple tapered polygons and chamfered 45-degree turns over abrupt 90-degree track bends. Reserve useful signal corridors, ground-return paths, via access and thermal regions. Do not maximize supply copper indiscriminately or extend a noisy switching node.
- Plan polygons directly from current-flow topology and actual routing space. A buffered track or routed centerline may be a starting point but must not dictate the final polygon boundary.

### Justified constrictions

A local constriction is permissible when it serves an identifiable engineering purpose, such as:

- Clearance to an actual obstacle, necessary via antipad, board edge or keepout. An ordinary signal via is not sufficient justification when a viable alternative location exists.
- A constrained pad escape or layer transition.
- A planned signal-routing corridor or preservation of a reference plane.
- A change in downstream branch-current demand.
- An intentional thermal relief or assembly requirement.
- A manufacturer-specified electrical or physical constraint.

Keep necessary constrictions as short as practical. Use direct, orderly transitions between wide and narrow sections. A polygon need not be symmetric, uniform-width or regular in shape.

### Avoid unnecessary geometry

Avoid unexplained necks, repeated width oscillations, abrupt notches, redundant vertices, unnecessary zigzags and decorative expansions. Do not preserve artifacts of rasterization, centerline buffering or Boolean clipping when a simpler legal boundary is available.

If a neck can be removed or widened without compromising other design requirements, prefer the simpler geometry. Check surrounding free space before accepting a constriction. Do not fabricate an obstacle or electrical rationale to justify it.

Do not substitute unrestricted power pours for intentionally planned source-to-load copper. Both trunks and branches may use properly sized tracks, polygons or a combination.

## Inspection and acceptance

- Inspect actual conducting copper, including native wide tracks and filled polygons after clearance and fill, not zone outlines alone. Provide isolated per-net/per-layer true-scale filled-copper views with neutral context and no overlapping track shading, rainbow net palette, or PDN overlay obscuring the outline. Show holes, pad access, vias and actual necks. Provide a separate overlay with source/load locations and current density/voltage drop when available. A visual bottleneck is a candidate high-resistance region, not proof of current density or resistance; use measured cross-section and current-path evidence to confirm.
- Compare the accepted M4 fill to the final fill by net and layer, checking newly removed copper, unrelated via intrusions, minimum conducting necks and connectivity. Every deliberate change must have a reviewed justification; no unexplained losses. Trace significant source-to-load paths, including shared trunks, branch junctions, pad connections, thermal spokes and via transitions.
- Inspect unused adjacent copper space on the current path; explicitly compare a wider shaped-polygon option with the minimum-width track, including via banks and branch transitions. Reject avoidably narrow power paths even if their DC drop passes. Record why remaining unused space is reserved or widening is not beneficial.
- Identify significant local minima in conducting cross-section relative to adjacent regions. Inspect actual free space on the relevant layer, including intentional reservations and return-path requirements.
- For each significant constriction, record its location, layer, geometry, reason and applicable load cases. Where no engineering purpose is identifiable, simplify or widen it locally and recheck.
- Size via banks and branches from applicable electrical requirements, not merely minimum fabrication dimensions.
- Evaluate actual copper geometry using appropriate DC resistance/current distribution, thermal and dynamic PDN analysis. Electrical qualification establishes feasibility; it does not justify avoidable geometric inefficiency.
- Compare plausible local alternatives using electrical performance, geometry simplicity, routing-space consumption and reference-plane continuity. Do not sacrifice ground quality or unrelated critical routing for a marginal resistance improvement.
- Use scoped geometry/checkpoint verification for authored polygons. Preserve the parent, candidate, actual layer views and independent connectivity/DRC evidence. Follow the applicable project review gates.
- Recheck critical paths after subsequent routing and final fill. New constrictions or material changes reopen affected review.
- Accept a necessary, electrically qualified constriction regardless of appearance. If required evidence is absent, mark qualification pending.

## Limits

There is no universal minimum polygon width, symmetry requirement, taper length, via count or permissible neck ratio. Use project-specific requirements and actual manufacturing constraints. A narrow section is not automatically defective, and a wide region is not automatically good.

Total copper area, continuity and DRC do not establish electrical performance. A geometry-derived resistance proxy is not a field, thermal or transient simulation. Record actual stackup, copper/plating, load assumptions, model limitations and the provenance of numerical requirements. Use external simulation where installed tools lack coverage.

## References

- [Power plane neckdowns](../../../kicad-pi/references/power-integrity/power-plane-neckdowns.md)
- [PDN validation](../../../kicad-pi/references/power-integrity/pdn-validation.md)
- [ADI AN-136 switching power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [KiCad PCB Editor](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
