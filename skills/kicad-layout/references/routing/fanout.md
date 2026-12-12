# Fanout

Fanout is physical architecture, not a general-router task. Co-design all
dense-package pad escapes, critical topology and nearby placement before M3.
Use actual transformed copper, holes, rules and layer roles; component bodies
and courtyards alone are not copper-routing obstacles.

Evaluate inward (including residual space around exposed pads), outward,
mixed, tangential and staggered escapes, direct component connections and
actual plane connections. Do not require a via for each signal. Select the
joint topology by accessibility, congestion, SI/PI and fabrication constraints.

Use the [fanout-audit contract](../../../../docs/ROUTING.md#mandatory-fanout-audit-m3-and-m4).
All physical pads must be inventoried and all dense connected pads must have
simultaneously feasible geometric paths to usable destinations. A legal via
without a continuation is not an escape. M3 requires fresh passing JSON and
SVG; M4 protects and rechecks the complete witness after every critical group
and filled-zone change. A failed or stale audit blocks acceptance.

References: [TI](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf),
[KiCad](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html),
[Analog Devices](https://www.analog.com/en/resources/app-notes/an-136.html).
