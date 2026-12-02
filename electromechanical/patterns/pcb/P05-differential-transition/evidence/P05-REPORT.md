# P05 differential-transition evidence

Status: **blocked, not validated.**

The native KiCad design and native checks are complete:

| check | result |
| --- | --- |
| schematic ERC | 0 violations |
| PCB DRC | 0 violations, 0 unconnected items for both variants |
| kicad-scene lint | no findings for both boards |

The four-port openEMS model is not usable. The solver log reported that every
signal and inner-plane box primitive was unused. The observed symmetric coarse
run produced Sdd21 = -140.357 dB and Scd21 = -151.461 dB, which indicates no
meaningful differential transmission. The asymmetric variant did not complete.

These numbers are a model construction failure, not a physical result. No
mixed-mode insertion loss, return loss, mode conversion or delay-imbalance
claim is made for P05. The committed `p05_evidence.json` records the failure.

The next step is to rebuild the via transition model with explicit,
mesh-aligned copper and a verified port reference, then repeat the four-port
simulation before marking the pattern validated.
