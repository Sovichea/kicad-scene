# Mandatory physical layout acceptance

Manager policy from human review of the completed G3 routing candidate,
2026-12-09. Applies to subsequent kicad-scene designs unless explicitly
superseded by the manager. Catalog examples are evidence of transferable
practices, not authorization to violate project requirements.

## Engineering practice

### Before placement and routing

- **Use simple orthogonal and 45-degree routing.** Straight copper segments
  must follow multiples of 45 degrees in the board routing axes. Prefer
  straight pad-center escapes normal to the pad row, and aligned via rows
  with uniform pitch and setback where feasible. Use a minimal 45-degree
  transition to negotiate obstructions; do not use arbitrary-angle direct
  segments or arbitrary radial via searches. Preserve explicitly required
  native arcs/tuning structures and approved nonstandard geometry; do not
  silently treat freeform repairs as an exception. Check straight segment
  angles after every route/edit/import and visually review coherent bundles.

- **No via-in-pad on ordinary pins; IC exposed thermal pads are exempt.** Reserve manufacturable off-pad escape/via sites.
  Check actual transformed solderable pad polygons, drill and annulus
  geometry and solder-mask openings, not just via centers or rectangular
  pad bounds. Do not place via drills or annuli within ordinary solderable lands. IC exposed thermal pads may contain intentional thermal-via arrays; preserve their approved assembly process. Keep ordinary-pin via annuli outside solderable pad lands and
  join by deliberate short copper. Audit footprint-integrated drills as well
  as board vias. If a supplied footprint conflicts, resolve the library/
  assembly issue explicitly; never silently change an approved footprint.
- **IC exposed thermal pads: solid copper connection.** Do not use thermal
  relief on an IC exposed thermal pad. Use solid local copper and
  appropriately distributed ground/thermal vias (including intentional thermal-pad via arrays), with no bottleneck
  between the pad and its plane access. Center a single intentional via on
  each discrete exposed thermal land, or center a deliberately symmetric
  multi-via array within the land. Preserve justified manufacturer-defined
  footprint arrays and solder paste and mask
  requirements. Check actual filled geometry, not the zone default alone.
- **Every ordinary SMD GND pad needs its own dedicated via.** Assign at
  least one distinct local via to every physical GND pad; no via may satisfy
  two ordinary pads, even adjacent same-net pins or repeated pin numbers.
  Additional vias depend on return current, loop geometry, thermal path and
  manufacturer requirements. Use a short, direct pad-to-via connection on
  the pad's normal escape axis; use a 45-degree transition only for a real
  obstruction. Do not count a shared via, a connected same-net component,
  an incidental ground pour or a nearby unconnected via as a dedicated
  drop. Store the physical pad UUID, allocated via UUID(s) and direct
  connection evidence; verify distinct ownership and actual copper.
  Intentional centered thermal-pad vias may be directly in the exposed pad.
  Check physical repeated pad instances individually. For an existing
  plated through-hole terminal document actual layer connection and whether
  it provides the required local drop; do not invent unnecessary drilled
  structures or assume equivalence without review. Avoid unnecessary plane
  perforation while satisfying the per-pad requirement.
- **Controlled impedance is a pre-routing design input.** For each
  applicable interface establish target impedance/tolerance from the exact
  device/interface and approved requirements. Use the actual fabricator
  stackup, layer/reference arrangement, dielectric thickness and Dk at
  relevant frequency, copper thickness and solder mask where applicable.
  Select the physically applicable transmission-line type (microstrip,
  stripline, grounded coplanar or coupled structure), then synthesize the
  width and, where applicable, spacing/gap and reference geometry using an
  appropriate validated calculator, field solver or fabricator data. Save
  inputs, units, tool/method and results. Differential impedance must use
  a coupled-line calculation, not independent single-ended synthesis.
  Do not treat a default trace class or calculator target entry as evidence
  of the result. Missing stackup or interface data must be resolved or
  escalated before routing the affected controlled-impedance group.
  Use these dimensions in placement, reserved corridors and routing rules.
- **Short RF paths.** Inspect reference matching and launch geometry.
  Orient and place matching elements to minimize avoidable pad-to-pad
  distance and detours, preserve the topology, provide short shunt return
  drops and maintain the intended reference and transmission-line geometry.
  Use actual pin locations and total routed lengths, not merely component
  center distances. Do not blindly match reference widths to a different
  stackup.

## Inspection and acceptance

### During routing and final verification

For critical groups inspect the actual routed widths, pair separation,
transitions, reference continuity, coplanar ground spacing (if applicable),
local necks, and matching topology against the synthesis. Re-evaluate
affected calculations for material geometry changes. Protect accepted
critical paths while routing ordinary connections. Reroute avoidable
detours and unintended discontinuities.

Audit every actual via/pad overlap, centered IC exposed thermal-pad arrays,
straight segment angles, and every physical GND pad's uniquely allocated
via-drop arrangement against current fill. Reject shared assignments and
non-normal, unnecessarily staggered or freeform fanout even if DRC passes.
Use independent geometric checks, actual layer renders and native DRC.
A zero-open result cannot establish any of these criteria by itself.

Inspect each clipped or overlapping silkscreen item and native warning
individually. Adjust position, orientation, size within legibility limits,
or permitted footprint legend geometry; preserve reference identification.
Rerender and rerun DRC. No unresolved clipping or overlap warning is accepted
by blanket waiver. Inspect readable designators and connector legends in the
assembled-board view, not only the DRC report.

## Limits

All applicable items are mandatory internal acceptance checks. Distinguish
pre-routing engineering synthesis and post-routing geometric verification
from later measured impedance, RF tuning, SI/PI, EMC, thermal and hardware
qualification. No requirement to simulate every ordinary component.
After placement approval complete routine corrections autonomously; escalate
only material placement/technology changes or genuine blockers.

## References

- [Controlled impedance](../stackup/controlled-impedance.md)
- [Via in pad and microvias](../vias/via-in-pad-and-microvias.md)
- [RF placement](../placement/rf-placement.md)
- [KiCad PCB editor documentation](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
