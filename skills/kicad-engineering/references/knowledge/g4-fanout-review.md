# G4 fanout review

Source: manager review of G4 (four screenshots, including a manager-corrected
ESP32 module via-drop example). Prior checkpoint e1f4fbeec88494d0ad5d296eedf21e51ce0da6e6.
Private screenshots, pad locations and board geometry are not published.

Manager requirements: simple 90/45-degree routing, dedicated ground via(s)
per ordinary ground pin (no shared assignment), centered vias in intentional
thermal pads, straight pad-normal fanout and coherent via rows where possible.
The corrected example illustrates a parallel row of dedicated off-pad drops,
with a deliberate jog around a real constraint rather than arbitrary angles.

Root cause: the G4 local repair helper searched radial directions in
15-degree increments and tried a direct arbitrary-angle line before
orthogonal/45-degree alternatives. Its ground-placement skip condition
treated any sufficiently nearby GND via as enough. Its final audit unioned
ground pads, tracks and via copper, then tested reachability to any via or
plated hole in a connected component. Thus two pads sharing a single via
passed. It did not check exclusive pad-to-via allocation, straight segment
angles or centering of thermal-pad vias. The earlier 106/106 connected
ground-pad metric was not a dedicated-via pass. This is an acceptance defect.

Inspection of the actual private G4 geometry: 69 of 624 straight track
segments deviate from the nearest multiple of 45 degrees by more than
0.05 degrees; 43 of those are GND. The module screenshots show shared
corner and adjacent ground-pin drops and visibly offset exposed-pad vias.
The exact counts of all shared assignments and off-center vias have not
yet been audited. Native DRC and the prior DC PDN result do not detect
these issues.

Corrective policy: plan ordered via sites from physical pad normals before
placing drops, enforce distinct physical pad/via ownership (an injective
assignment, not merely graph reachability), prefer straight cardinal
escapes and use minimal 45-degree jogs only where needed; center thermal
vias on discrete lands or center a symmetric array on a larger exposed
land. Retain intentional manufacturer-defined arrays where justified.
Independently check angles, direct local paths, pad clearance, actual fill,
and dedicated-via allocations, then inspect the local geometry. Rerun
native checks and PDN for any changed board before claiming acceptance.

This checkpoint records requirements and verified defects only; no new PCB,
automated production gate or new PDN result is claimed.

Scope of this historical lesson: dedicated ground drops and pad-normal rows
were required for the reviewed design. For new designs apply the current
mandatory fanout audit and approved electrical constraints; do not infer a
universal outward/normal pattern or compulsory via on every pad from the
example. Preserve dedicated return drops where the design requires them.
