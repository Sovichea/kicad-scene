# Fanout

## Engineering practice

Fanout is physical architecture, not a general-router task. Co-design all
dense-package pad escapes, critical topology and nearby placement before M3.
Use actual transformed copper, holes, rules and layer roles; component bodies
and courtyards alone are not copper-routing obstacles.

Evaluate inward (including residual space around exposed pads), outward,
mixed, tangential and staggered escapes, direct component connections and
actual plane connections. Do not require a via for each signal. Select the
joint topology by accessibility, congestion, SI/PI and fabrication constraints.

Use `fanout-plan` to construct and jointly allocate complete local escape
paths, then inspect the resulting allocation JSON and independently audited
SVG. Compare explicitly permitted placement alternatives if the draft fails.
If allocation is partial, read `joint_recovery.pads` in the allocation JSON.
Re-plan named competing pads jointly rather than locking their current vias or
rerunning the general router. Use `blocker_diagnostics` for pads that have no
retained options and the [recovery decision order](../../../../docs/ROUTING.md#construct-a-simultaneous-draft-before-m3)
before changing placement. The report is relative to one selection, not a
proof of physical impossibility.
For supply/return distribution follow the mandatory
[polygon-first power copper policy](power-polygons.md): plan actual source,
load and decoupling pad contacts with shaped variable-width copper before
allocating ordinary escapes. Use a uniform power track only if sufficient
reasonably uniform space exists. Do not make a nominal-width onward track
a mandatory power destination. Nominal track widths are preferences; explicit
electrical and fabrication minima still bind. Retain RF/impedance constraints.
If a track-based power fanout fails, trial directly authored polygon copper
and actual disposable fill, then verify connectivity, cross-section, clearance
and combined reservations before escalating requirements or moving parts.
If the tool cannot represent or validate the polygon, report the capability
gap and block acceptance rather than claim physical infeasibility.
For crystal, RF matching, switch-node or other required direct launches, bind
`pad_requirements` to the exact external pad(s), permitted layers, length and
via budget. Prioritize these paths during joint allocation; an ordinary
corridor cannot satisfy the contract. Use a whole-net no-via policy where
needed. Separately verify complete critical groups and electrical metrics.

If package geometry conflicts with a requirement (including via land/drill,
trace width or hole spacing), promptly inform the human with measured pad
pitch/gaps, required copper and drill envelopes, rule provenance, affected
pads and a dimensioned SVG. Compare compliant topology/placement options and
isolated, explicitly hypothetical rule sensitivity trials. Show their actual
verified coverage, not just rejected-candidate counts. Explain whether the
exclusion is local or merely a search limitation. Recommend a concrete option
and await the human's decision on changed requirements or an experienced
routing approach; never silently relax approved rules. Record the decision
and reopen affected gates before using it in production.

## Inspection and acceptance

Use the [fanout-audit contract](../../../../docs/ROUTING.md#mandatory-fanout-audit-m3-and-m4).
All physical pads must be inventoried and all dense connected pads must have
simultaneously feasible geometric paths to usable destinations. A legal via
without a continuation is not an escape. M3 requires fresh passing JSON and
SVG; M4 protects and rechecks the complete witness after every critical group
and filled-zone change. A failed or stale audit blocks acceptance.

## Limits

The local onward-exit witness is conservative and does not establish full-board
routability, signal integrity or manufacturing qualification. Reopen M3 if
simultaneous escape cannot be demonstrated without changing approved placement
or constraints; do not substitute a different router for physical correction.

## References

[TI](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf),
[KiCad](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html),
[Analog Devices](https://www.analog.com/en/resources/app-notes/an-136.html).

Before freezing dense placement, use `requirement_review.placement_pressure`
when constructive fanout is blocked. Rank shared bottlenecks by distinct
failed pads, not by how often a search sampled one obstacle. For a neighboring
part, test a legal translation or rotation; for power fill, a keepout, or a
tuning reservation, keep the boundary intact and compare a different side,
layer, or via bank first. Check launches jointly again after any placement
change, then rerun independent copper and clearance checks. This report
compares bounded trials; it does not prove a placement is unroutable.
