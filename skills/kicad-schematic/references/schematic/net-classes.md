# Native schematic net classes and rule areas (KiCad 10)

Use native objects, not graphical imitations, for new designs and substantial redesigns.
A net class is a reusable electrical/physical property policy; a physical routing
group is an ordered set of terminal connections. Neither substitutes for the other.

## Engineering practice

### G0 and M1: design class properties together

Use the approved project PCB technology baseline as the Default class policy.
Derive special classes from actual interface, current, voltage, isolation,
impedance, timing and fabrication requirements. Present a concise class table:
name, intended nets/interfaces, nominal width, clearance, via diameter/drill,
applicable differential width/gap, layer restrictions and any required hard
minimum/maximum, rationale and source. Inherit unchanged properties from Default
where supported. Distinguish preferred routing geometry from mandatory electrical
or manufacturing constraints; KiCad nominal class track/via sizes are not
automatically hard DRC minima. Use applicable native custom rules for mandatory
limits where needed. Do not invent classes for every net, make every bus
length-matched, or assume every functional class needs a different width.
Only instantiate useful classes; group equivalent repeated interfaces without
merging their independent physical routes. Obtain approval for material departures
from the baseline. Record unresolved stackup-dependent geometry with due stage;
do not make optional qualification a prerequisite for M1.

### G2: native graphical assignment

Define actual net classes and properties in the project `.kicad_pro` net settings,
not only in an agent's JSON or report. In the authored `.kicad_sch` prefer:
- a native schematic rule area enclosing/intersecting only the intended related
  wires, bus, labels or pin connection geometry, with a native directive label
  attached to its border and its `Net Class` field set to the defined class;
- a native directive directly attached to an individual wire or bus where that
  is clearer (a bus directive applies to all its members);
- a `Net Class` field on a real net label, or narrowly scoped native project
  assignment patterns when these better express the intent (e.g. named rails).

Use areas for coherent groups such as SPI, UART, GPIO headers or memory signals
when appropriate to the geometry. Draw compact regions around short aligned
wire spans; do not lengthen wires merely to accommodate a region. Place readable
directive fields. Never create a bus, junction, wire connection or net rename
solely to assign a class. Do not enable unrelated rule-area attributes such as
exclude from board/BOM/simulation or DNP. Rule areas are schematic assignment
regions, not PCB routing corridors or board keepouts. A net can be assigned
even if its wire only crosses the area; inspect all affected objects, including
unlabelled nets, branches, power pins and repeated hierarchical instances.

KiCad 10 allows multiple class memberships. The effective property comes from
the highest-priority assigned class that defines it; Default supplies missing
properties. Do not assume first matching pattern, area precedence or largest
number wins. Avoid conflicting/overlapping assignments unless intentionally
designed and verified. Prefer simple unambiguous single-class membership when
current tools cannot resolve aggregate classes; never silently flatten or lose
a required rule. Use complete hierarchical net identities when resolving patterns.

### Schematic verification

Keep declarations, assignments and the intended membership table versioned in
the authoring source so regeneration cannot remove them. Check the actual
native objects and render the exact sheet including visible directives/areas.
Compare the expected and independently obtained actual membership for every
affected canonical net, check effective values and class priorities, check
untouched electrical connectivity, run ERC and record evidence. Include
class definitions, assignments, actual rendered areas and any exceptions in M2.

### G3–G6: propagate class policy to real copper

Consume the approved class definitions and resolved memberships for each net
when sizing fanout, via drops and routing corridors. Keep the separate physical
routing-group inventory with endpoint order, widths/gaps, permitted layers and
via plan. A class may contain several independent bundles; one physical bundle
may contain compatible members from different classes. Use coordinated
subgroups or explicit geometry if the router cannot support mixed properties.
Use explicit class-specific nominal route dimensions and applicable hard minima;
never substitute global defaults or fabricate timing constraints. Check
actual track/via geometry against project, electrical and fabrication policy.
Keep the same effective class map and rule settings across authoring, routing,
DRC, fill, checkpoint verification and native delivery. Recompute the
constraint fingerprint and affected checks after any assignment/property change.
Verify native schematic, project and PCB agree, and retain class/route audits
with the relevant review. Export editable native files, not just a sidecar.

## Inspection and acceptance

Confirm native project definitions, actual class memberships and effective
properties against the approved policy. Inspect the rendered schematic, run
ERC, verify parity and check actual routing dimensions against applicable
rules. Retain evidence for the exact candidate revision.

## Limits

### Capability and fallback discipline

Discover installed authoring, rendering, netlist and constraint capabilities.
If native area/directive authoring is unavailable, use a verified native KiCad
editing/serialization path only when supported by the actual version; keep the
source reproducible. Otherwise use a supported native label/pattern assignment
or explicit project membership with exact canonical net identities, with a
reasoned exception for missing graphical assignment. Check actual KiCad
membership where native KiCad is available; never claim a graphical area exists
when only patterns or sidecar intent exist. Verify that the production router
and constraint resolver consume the same memberships and nominal properties.
If not, propose a concrete supported alternative, including a verified explicit
mapping and route intent where valid, or implement/test the missing capability.
Do not promote production routing on unverified, silently dropped constraints.
A missing optional visual feature is not an electrical M1 blocker.

## References

- [KiCad 10 schematic net classes and rule areas](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
- [Native net class integration](../../../../docs/NETCLASS-SUPPORT.md)
