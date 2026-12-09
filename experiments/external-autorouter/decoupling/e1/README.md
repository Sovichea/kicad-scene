# Experiment E1: electrical-objective screening (unqualified)

## Decision and baseline

Double-sided assembly is permitted. Retain D3-reference-clean unchanged. The decoupling placement-prior PoC stopped at D3; this is a read-only investigation of an electrical objective, not a new routed board. Compare C and D3 using native stored filled copper and identical artificial voltage boundaries. Both native inputs retain their archived SHA-256 and zero native opens/DRC findings/parity issues, subject to five inherited exclusions. No new native DRC was necessary or claimed; no PCB edited. No restricted vendor data used.

- C PCB: `9eb9be4f3d3350fbbec298d028abb2e126677f2ac9fac4804a7c917803575d03`
- D3 PCB: `9ca4fd47d13679ecd03fe2909fb4e80b71221467d0e3596e2c93975cda542779`
- Core branch baseline: `8624e1ed6b119470b04af4affe2949d1a1229f39`. Local supplied core PDN `__init__.py`, `geometry.py`, `solver.py`, `intent.py` Git blob identities match that branch exactly. The local core archive is used, not a complete fresh checkout.
- Reference repo now has regenerated public catalog at `2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2`; package `a8148e0a3e4d8df7d8370294bb1a0d0899eb8f4d09f3e0a329a7a052ac0b7264`. Remote catalog CI reports failure; E1 uses neither the old nor new catalog, and does not claim the new package was independently downloaded/verified.

## Actual route-path audit

Use same-net native track centerline vertices and via positions, extending the prior B straight-track metric convention to record actual path objects. Trace-only path absence does not establish a PCB open. Exclude zones, pad-body contact, and true current distribution. Equal layer spacing of the recorded nominal 1.6 mm board thickness is only a geometric path-ranking assumption. D3 trace audit repeats byte-identically. Nine of ten terminals have an explicit path; C24 GND has no such path in the restricted model. C16 and C19 share ground via `8fcad19d-40e5-47c3-89eb-6ab091c69dc8` (0.4064/0.2032 mm), at (148.6, 88.8) mm, and F.Cu 0.102 mm track `f0b56645-2cce-41d4-8d4c-fb65d9e38268` to U1.C13 (0.565685 mm). C16 and C19 bottom return paths before that via are 1.205330 and 2.479594 mm respectively. The audit establishes a shared explicit branch, not the fraction of current through it.

## Synthetic two-port DC access test

Reuse existing `kicad_scene.pdn` solver and its filled-copper mesh, no alternate solver. Ideal 3.3 V voltage boundaries at U1.C17 and U1.E11 and 0 V at U1.C13 in both boards. Apply one synthetic 0.1 A current excitation between capacitor terminals (C16 or C19), leave the other at zero test current; record voltage drop / current to give self and cross transfer resistance in mOhm. These are not real capacitor DC loads or operating MCU currents. Placeholder budget is not an acceptance gate. Uniform 35 um copper, 25 um via plating, 58 MS/m conductivity at 20 C and equally spaced 0..1.6 mm copper layers are provisional agent-selected assumptions, since the native board has no defined detailed stackup. No AC/transient/ESL/ESR modeling. Full-board runs use actual stored fills. Optional local window (143,85)-(161,102) mm insulates at its cut boundary and excludes pads/vias centered outside; it is a sensitivity study, not a full-board estimate.

| Scope / grid | C self C16 | D3 self C16 | C self C19 | D3 self C19 | C cross | D3 cross |
|---|---:|---:|---:|---:|---:|---:|
| Full 0.25 mm | 185.459 | 50.383 | 56.177 | 56.515 | 6.438 | 6.401 |
| Local 0.125 mm | 65.083 | 34.965 | 49.945 | 27.784 | 6.713 | 6.508 |
| Local 0.08 mm | 51.033 | 27.862 | 35.273 | 23.241 | 5.899 | 5.696 |

All values mOhm, deliberately unqualified. Full 0.5 mm D3 mesh reported C16 disconnected despite native connectivity; 0.25 mm resolved both ports but warns of mixed-net cells and sub-cell features. Full 0.125 mm solves were terminated after >5 min without completed paired matrices. Local solves meet balance and reciprocity checks but both fail the 1 mOhm absolute convergence gate: maximum entry delta C 14.672 mOhm and D3 7.103 mOhm. This tolerance is a numerical screening choice, not a PI requirement. Local D3 0.08 mm still reports isolated mesh nodes, which may include cut-boundary artifacts. No inference that D3 is electrically superior or that shared return is harmless. The cross value is not the resistance of the shared via alone. All 12 existing core PDN and five focused tests passed. No new copper or route candidate. Stop this checkpoint as unqualified.

## Reproduce

Use Python with the supplied core source (`PYTHONPATH=.../src`), NumPy/SciPy/Shapely. The actual runs used `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`. From this directory, run `python trace_path_audit.py GEOMETRY.json OUTPUT.json` with C, D1, and D3 geometry from the archived D3 evidence. Run `python access_probe.py PCB OUTPUT.json --cells .25` on C and D3, then `python access_probe.py PCB OUTPUT.json --cells .125 .08 --roi 143 85 161 102`. Use output names shown in this directory; `python summarize.py` generates the checkpoint report. `--cells .5` reproduces coarse D3 disconnect; full `.125` is an expensive unfinished experiment. Run `pytest -q test_e1.py` and the existing core `tests/test_pdn.py`. Numerical values may vary with solver/library versions. Native PCB and fill hashes bind each measurement to its input. Full original PCB archives are retained separately; no vendor artifacts are published.

## Next gate

Obtain the actual six-layer build-up, copper/plating tolerances, capacitor DC-bias/ESR/ESL data and credible MCU transient requirements. Improve or independently validate narrow-track/terminal representation and numerical convergence before a resistance-driven edit. For AC/PI, use qualified distributed copper/via/plane parasitics and component models; ngspice can solve the resulting network, but does not extract the board parasitics itself. Compare one explicit return-path alternative against unchanged D3 with the same verified model and native preservation gates. Do not continue arbitrary capacitor relocation or fabricate PI signoff.
