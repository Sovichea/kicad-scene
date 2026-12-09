# G3 human physical-layout review

Source: manager review on 2026-12-09, seven native KiCad screenshots and
five explicit feedback items on the private G3 routed project. The manager
praised the routing quality for this relatively small board, subject to
the following corrections. This is not fabrication approval.

The native G3 checkpoint (`f7b476331da392052a599129515afc9b0ece7c84`)
had zero opens, parity issues and DRC errors, yet its own report recorded
17 via centers inside SMD pads, three silkscreen warnings and unqualified
RF/USB geometry. Human review identified additional ground-return and
exposed-pad connection concerns, and an avoidable antenna matching detour.
The screenshots of thermal-pad geometry, missing/insufficient local via
drops, legend conflicts and the transmission-line calculator illustrate
why native DRC and connectivity alone are insufficient. The calculator
screenshot supplies example inputs and a target, not a verified impedance
result for this design.

Manager acceptance rules:
1. Never use ordinary-pin via-in-pad. Subsequent manager clarification: intentional IC exposed thermal-pad vias are exempt.
2. Never use thermal relief on IC exposed thermal pads.
3. Every GND pad must have one or more local via drops, depending on its
   current path requirement.
4. Inspect and adjust every clipped/overlapping silkscreen warning
   individually.
5. Shorten unnecessarily long antenna feeds and calculate the appropriate
   transmission-line type, trace width and spacing for controlled-impedance
   critical paths (including RF and USB) before routing.

The [physical layout policy](../../../kicad-layout/references/routing/physical-acceptance.md)
and execution checklist now encode these checks. This is a requirements
and knowledge checkpoint only. G3's connectivity result is retained, but
its physical-layout acceptance is reopened. No corrected board, numerical
impedance result, automated coverage, fabrication or hardware qualification
is claimed. The next correction should establish actual stackup-dependent
RF/USB constraints first, then rework the affected copper and annotations
from the immutable G3 parent. Preserve approved mechanical and schematic
intent and escalate only material changes. Private review images and
coordinates remain outside Git.
