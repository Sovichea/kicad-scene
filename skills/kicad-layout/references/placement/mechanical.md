# Mechanical

## Engineering practice
### Mandatory manual mechanical placement gate

Before automatic component placement or routing, establish the board
outline, board coordinate datum, enclosure/panel interface and mechanical
anchor list. Immediately after M2 approval, perform the
[board sizing and feasibility assessment](functional-clusters.md#board-sizing-and-feasibility)
before freezing geometry. Use supplied fixed outlines as constraints;
otherwise propose sufficient area for routing, assembly and access, not
a minimum-area board. Preliminary SVG floorplans may be developed for
mechanical review without treating their poses as approved. All connectors (including terminal blocks, headers, sockets,
USB and RJ45) and all mounting holes must be manually positioned by the
user or responsible engineer, or taken from an explicitly approved
mechanical drawing, CAD model or coordinate table. Also treat mechanically
constrained switches, buttons, displays, user-facing LEDs, antennas and
chassis contacts as anchors where applicable.

Manual placement means explicit coordinates and orientation, not a
requirement to use a particular GUI. An agent may propose a dimensioned
layout for review, but must not approve its own proposal or infer approval
from silence. If mechanical intent is missing, develop a dimensioned
proposal based on known functional and mating requirements, state assumptions,
recommend poses and request the specific approval or missing constraint.
If a fixed outline or anchor arrangement is inadequate, assess alternatives
and recommend one with tradeoffs before requesting a decision. Keep the
placement/routing gate blocked until required approvals are obtained;
diagnostic planning and other authorized design tasks may continue.

### Mobility classes

- Mechanical anchors: immutable approved positions/orientations during
  automated placement, routing and congestion recovery.
- Engineering-critical parts: engineer-defined poses or explicitly bounded
  movement, preserving oscillator, decoupling, switching-loop, analog,
  RF and other device-specific placement requirements.
- Flexible parts: explicitly authorized SMD components within their
  assigned functional regions and electrical constraints.

### Connector alignment

Group connectors by intended mating interface or board edge. Align the
actual mating faces to an approved mechanical datum and orientation. For
side-entry terminal blocks intended to form a row, align their wire-entry
faces and check terminal pitch, screw access, connector body clearance,
cable approach and labeling. Equal footprint-origin coordinates alone do
not prove alignment. Use actual footprint/datasheet/STEP geometry and
origin-to-face offsets. Measure perpendicular face offset and orientation
against the approved datum and tolerance; allow intentional stagger or
overhang only when specified. Preserve pin numbering and mating direction.

During preliminary planning, compare permitted connector orientations
against real mating constraints and physical pin-order conflicts using the
[connectivity groups policy](../routing/connectivity-groups.md). A legal
180-degree rotation may remove reversed-order crossings on a symmetric
header. Include the final pin-1 location and mating direction in the
approved proposal. Once frozen, any orientation change requires renewed
mechanical approval; a rotation is not an exception to anchor immutability.

### Mounting-hole pattern

Manually specify hole centers, drill diameter/type, plating or chassis net,
edge offsets and center-to-center dimensions from the approved mechanical
drawing. A symmetric rectangular pattern is a proposal, not a universal
requirement. Reserve screw head, washer, standoff, underside, tool and
installation envelopes. Check edge strength, electrical isolation,
support and access against actual requirements.

### Freeze and handoff

Save an approved dimensioned mechanical layout and anchor manifest
(project evidence, not an assumed built-in tool schema). Record each
anchor's reference, exact footprint and revision, side, x/y, angle and
coordinate convention, mechanical datum, tolerance, keepout envelopes,
and approval source/revision. Record outline and mounting pattern.

Set approved anchors fixed in pcb-geometry/1 and exclude them from all
movable lists, placement grids, coordinated trials and congestion-recovery
displacement. Preserve footprint identity, origin, angle, side, pad
positions and hole geometry. Reserve applicable placement/copper keepouts
or document mechanical envelopes separately if the tool cannot represent
them. A fixed flag alone is not evidence of approval. Preserve native locks
where supported and verify serialized poses independently. Moving an
anchor requires a newly approved mechanical revision and rerouting and
re-verification of affected copper. Never move an anchor solely to
obtain routing closure or a clean DRC.

## Inspection and acceptance
Before routing, check the approved layout and manifest: measured connector
face alignment and orientation, mounting-hole centers and spacing,
keepouts and assembly access, with tolerances and evidence. Review actual
3D geometry and plug/tool swept volumes where applicable; a 2D preview
cannot prove 3D fit. Missing approval or required measurements remain
blocked/incomplete, even with clean copper DRC.

Compare anchor identity and pose after each accepted optimization or
routing transaction and on the final serialized board. Reject unapproved
changes. For a scoped existing-board review, report mechanical defects
without relocating anchors or claiming unverified approval. Use targeted
kicad-scene queries and native objects for factual geometry; electrical
and mechanical conclusions require appropriate evidence.

## Limits
Intentional connector overhang or asymmetric hole patterns may be valid.
Do not invent universal alignment tolerance, hole edge offset or access
clearance. Use exact component/interface specifications, fabrication
constraints and approved drawings. This is a skill-level workflow gate;
do not assume a built-in manifest validator, 3D collision solver or native
lock exporter exists. Record manual or independent checks as needed.

## References
- [F](https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)
- [P](https://www.analog.com/en/resources/app-notes/an-136.html)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
