# Project PCB technology and assembly baseline

## G0: propose and obtain approval before commitment

For new PCB designs and substantial redesigns, establish a versioned project
baseline during preparation. Read existing approved project constraints first;
reuse them without asking again when their scope and applicability are unchanged.
Do not infer approval from a tool default, manufacturer minimum, previous
unrelated project, agent recommendation or general permission to continue.

Present one consolidated recommendation tailored to the requirements, with
units, rationale, applicable process evidence, alternatives for material
tradeoffs, and a request to approve or amend the baseline. Do not require
the human to supply every number from scratch. Preliminary research and
reversible feasibility studies may proceed with explicitly provisional
assumptions; do not commit exact package selections or physical design
constraints against an unapproved baseline. This is part of G0, not an
additional milestone. Record approval wording, scope, date/source and exact
baseline revision in the project review record.

## Required baseline fields

| Field | Required decision |
| --- | --- |
| Assembly | SMT/THT policy, manual or automated assembly where relevant, permitted assembly sides, rework/service constraints |
| Passive sizes | Smallest permitted chip resistor/capacitor package (state imperial/metric designation), preferred ordinary sizes by component family, exceptions |
| Fabrication | Intended fabricator/process/profile and dataset revision, or explicitly approved provisional process envelope; material and board thickness |
| Board geometry | Fixed outline, adjustable envelope or unconstrained; mechanical inputs and any actual size objective |
| Tracks | Preferred general signal width; minimum permitted local neckdown width and scope; nominal/minimum clearance; special net-class requirements |
| Vias | Preferred standard via finished drill and copper diameter, permitted smaller alternatives, minimum annular ring and hole/copper clearances; allowed via types and layer spans; no ordinary-pin via-in-pad; IC exposed thermal-pad via exception; via geometry and process |
| Copper layers | Number of layers and intended role of each layer, reference planes, routing permissions and protected layers |
| Physical stackup | Fabricator stackup ID/revision where available, ordered copper and dielectric thicknesses/materials, outer/inner copper weights and finished thickness; applicable impedance assumptions |

The preferred nominal geometry is not the hard manufacturing minimum.
Use the stricter applicable project, electrical and manufacturer limits.
Do not route every net at the minimum, or make a nominal width a universal
power/impedance requirement. Derive power, high-current, RF, differential,
high-voltage and other special geometry from actual requirements. Respect
approved exceptions and record local neckdown rationale. Define passive
limits separately from electrically required larger packages; check voltage,
power, bias, tolerance, thermal behavior, availability and assembly.
Apply the [mandatory physical layout policy](../../kicad-layout/references/routing/physical-acceptance.md).
No ordinary-pin via-in-pad. IC exposed thermal pads may use intentional thermal-via arrays. Reserve solid exposed-pad
connections and local ground via drops in placement. Resolve actual
transmission-line cross-section and synthesize controlled-impedance widths
and gaps before routing the affected group.
Do not silently introduce a smaller package, finer via, tighter clearance,
extra copper layer, different stackup or additional assembly side to recover
space or routing.

Use the existing manufacturer catalog and constraint resolver; see
[manufacturer profiles](../../../docs/MANUFACTURER-PROFILES.md).
Validate actual capability and scope; catalog entries and example values
are not a user's approval or proof of order availability. If exact fabrication
or stackup data is not yet available, identify the unknowns and propose an
explicit provisional envelope. Do not claim verified impedance or fabrication
acceptance from that envelope. Resolve data needed for actual routing and
manufacturing at the relevant gate; missing later qualification alone does
not block electrical intent.

## Lifecycle and change control

- G1/M1: confirm approved package/assembly policy against exact MPNs and
  footprints. Present any required smaller-package or other exceptions
  with rationale and alternatives before committing the affected selections.
- G2/M2: record the actual complete footprint inventory and confirm it
  conforms to the approved baseline.
- After M2, before freezing the board outline: assess feasibility using
  actual footprints, usable mechanical envelope, approved widths, via
  geometry, stackup and assembly sides. If inadequate, propose and compare
  specific alternatives with a recommendation. Do not shrink trace/via
  geometry or switch manufacturing processes silently. For unconstrained
  boards, prefer a more generous outline over unnecessary fabrication or
  assembly complexity.
- G3/M3: finalize and verify the approved physical stackup, actual layer
  roles, net classes, via types, fabrication constraints and placement
  plan together. Record the baseline revision and constraint fingerprint.
- G4/G5: use the same approved baseline and effective constraints for
  routing, fill, verification and native delivery. Compare serialized
  board/project settings and actual geometry against the approved baseline.
  Engine defaults are not authority; supply explicit values where supported.
  If a required feature is unsupported, report that limitation and propose
  a supported alternative rather than silently substituting technology.

A material baseline change requires a specific human decision with evidence,
tradeoffs and a recommendation, followed by rechecking and reopening affected
milestones. Do not reopen unrelated accepted work. Routine engineering
choices within approved limits remain the agent's responsibility.

## Review record template

Store in the project's existing design/review records (not in this master).
Include each field above, proposed and approved values, rationale/source,
status (PROPOSED / APPROVED / SUPERSEDED), applicable exceptions, revision
and approval evidence. Link actual stackup/profile identifiers and effective
constraint digest when available. Reuse the record at each milestone.

Use the approved nominal dimensions as the native Default net class policy;
derive special classes during electrical design and verify native graphical
assignments during schematic review. Follow
[native net classes](../../kicad-schematic/references/schematic/net-classes.md).
Class-specific preferred dimensions are not automatically DRC minima.
