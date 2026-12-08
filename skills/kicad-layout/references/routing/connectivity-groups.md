# Connectivity-aware pin assignment and group routing

## Engineering practice

### Design objective

Discover physical routing bundles from actual schematic connectivity and
transformed footprint pad geometry, not only net names, net classes or
declared buses. Distinct signals between the same two components or coherent
clusters can share a corridor even without an electrical timing relationship.
Plan them together before placement is frozen. Electrical rules take priority:
preserve required differential pairs, reference paths, isolation, power
geometry, sensitive nets and timing requirements.

### Pin assignment authority (G1/M1 and G2/M2)

For each interface record its physical pin/net map, mating direction and
which assignments are fixed or freely assignable. Propose a routing-friendly
mapping for new flexible headers. Explicitly obtain approval of the mapping
policy at M1; include the actual map in M2. A free header is not inferred from
its footprint or a generic GPIO name. Standard interfaces, existing cables,
mating boards, power/ground, safety pins, programmed firmware assignments and
human-defined pinouts are fixed unless their governing constraints are revised
and approved. MCU pin remapping requires checking actual alternate functions,
peripheral instances, boot/debug/strap roles, electrical capability, firmware
and all other affected connections; physical pin numbering never changes.

### Geometry-driven planning (post-M2 feasibility and G3)

1. Build an endpoint inventory from the serialized netlist and exact
   footprints: reference, physical pad ID, net, side, transformed coordinates,
   pad row/escape direction and other terminals. Discover distinct compatible
   signals sharing source/destination components or clusters. Partition by
   local pad rows, escape direction, routing corridor and electrical policy;
   not every net between the same references belongs in one bundle. Include
   auxiliary ESD, series resistors or termination in the path/branch plan.
2. In the dimensioned full-component SVG, draw the individual connections
   and their proposed common corridor. Compare lateral pad order at both
   ends relative to a common direction of travel, using real geometry, not
   numerical pad order or schematic symbol pin positions. Inspect row
   alignment, orientation, clearance, bends, via sites and other paths.
   For simple opposing linear rows, count inversions (pairs of connections
   whose relative order is reversed) as a crossing-risk metric, not a proof
   of routing feasibility. For multirow or non-facing pads use actual escape
   and corridor geometry rather than forcing a one-dimensional ordering.
3. Try permitted component orientations/positions first. For reversed rows
   a 180-degree rotation of a symmetric straight header may remove crossings.
   Verify mating face, keying, pin 1, cable approach, assembly access and
   nearby circuitry. Do not mirror a footprint, change assembly side, or
   move a frozen mechanical anchor without the relevant approval.
4. If geometry alone cannot resolve arbitrary ordering, optimize assignments
   among explicitly flexible pins in the schematic source. For example,
   an MCU row P0,P1,P2,P3,P4 facing a header with P1,P0,P4,P3,P2 can be
   mapped to P0,P1,P2,P3,P4 in physical facing order, if these assignments
   are free. Preserve each signal's function, source pin and all intended
   connections. For fixed pinouts propose alternative poses, escape layers
   or a coordinated crossover/transition plan. Do not silently change an
   external contract to avoid vias.
5. For changes to an approved schematic, present a concrete before/after
   physical pin/net table, SVG, estimated crossing/escape impact and any
   external consequences. Reopen the affected M1 intent if interface intent
   changes, and M2 for changed schematic connectivity; obtain revised
   approval before promoting dependent M3 or routing work. Revise the
   authoring source, regenerate actual schematic and netlist, rerun strict
   ERC, update PCB connectivity and verify parity. Update pinout tables,
   silkscreen, wiring documentation and firmware/interface definitions
   where affected. Never swap nets only in the PCB or relabel numbered pads.
   Unapproved trial mappings and poses remain diagnostic only.
6. Retain the group inventory, ordered real terminal IDs, chosen pin mapping,
   corridor/escape SVG, layer/width/gap/via budget and any exceptions with
   M3. Reserve sufficient corridor width for the group, including turns and
   transitions. Resolve avoidable crossing conflicts before M3 approval.

### Coordinated routing (G4)

Route a compatible discovered bundle as a single reviewed engineering unit,
not a sequence of independently optimized nets. Give it a common corridor,
coherent lateral member order, parallel segments where practical, coordinated
escapes and layer transitions, and legal clearance to protected copper.
Select priority by electrical criticality and corridor scarcity; preserve
the M4 critical-path gate before ordinary group routing.

Use `pcb-route-group/1` in `route --checkpoint` for supported atomic groups
with the ordered member list and real from/to pad IDs. The current kernel
supports 2–8 distinct nets per ordered group, shared width/gap, mandatory
`max_skew_mm`, planar automatic corridor search and limited explicit
multilayer transitions (see `docs/ROUTING.md`). Do not invent tight skew,
impedance or length matching for unrelated GPIOs. Where the schema needs a
skew limit without an electrical requirement, document a permissive finite
geometric acceptance bound based on the intended route region/length budget;
do not add tuning meanders just for appearance. Do not claim electrical
timing verification from that bound.

When an atomic group is unsupported (e.g. large/mixed-width or complex
multilayer bundle), plan the entire corridor first and use compatible
ordered subgroups or explicitly coordinated authored geometry/branch
checkpoints, with independently verified actual copper. Retain the parent
for bundle rollback; review the combined result before accepting the bundle
as complete. Reserve the remaining members' lanes and via sites throughout;
do not use unsupported group schemas or silently fall back to greedy
per-net routing. A necessary individual escape or crossing is acceptable
with documented electrical/geometric rationale. Do not force unrelated
paths into a group when grouping would compromise their requirements.

## Inspection and acceptance

Inspect actual per-layer SVG and group audit, remaining terminal coverage,
crossings/transition count, lengths, via access, protected references and
DRC. Reject partial bundles as complete; correct pin-order or placement
causes upstream rather than repeatedly invoking the router. Final fill,
strict DRC, actual connectivity, parity and relevant group/reference checks
remain mandatory.

## Limits

The screening engine identifies candidate physical groups and simple pad-order
conflicts. It does not automatically optimize approved pin assignments or
provide arbitrary coordinated routing. Candidate groups require engineering
review.

## Relationship to native net classes

Use the [native net class policy](../../../kicad-schematic/references/schematic/net-classes.md)
for class definitions and graphical schematic assignments. Multiple SPI
interfaces may share SPI property policy but need distinct physical bundles.
Build physical groups from endpoint topology, not class names. Verify each
member's effective nominal width, clearance and via properties from the
approved class map. If a group has incompatible member dimensions or
electrical requirements, use compatible coordinated subgroups or verified
authored geometry rather than weakening constraints to fit one shared-width
router request. Inspect combined routing and retain the parent corridor plan.


For an actual placed `pcb-geometry/1` snapshot, the deterministic screening
command `python -m kicad_scene.routing.planning placed.json --output
placement-screen.json --svg placement-screen.svg` identifies candidate
physical bundles and pad-order conflicts. Inspect the generated artifacts;
the screening report is not a routing or feasibility guarantee.

## References

- [Production routing](../../../../docs/ROUTING.md)
- [Placement screening](../../../../docs/PLACEMENT-SCREEN.md)
