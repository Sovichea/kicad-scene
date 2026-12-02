# Electromechanical gate status

This page records the gate closures after the T0 baseline. The
[T0 report](ELECTROMECHANICAL-T0-REPORT.md) remains the baseline record.

## Current gates

| pattern | gate | evidence | remaining work |
| --- | --- | --- | --- |
| P01 | validated | `p01_evidence.json` | none |
| P03 | partial | `p03_evidence.json` | mesh independence and boundary sensitivity |
| P05 | blocked | `p05_evidence.json` | full-wave model reconstruction |
| P11 | validated | `p11_evidence.json` | none |
| M01 | partial | `m01_fea.json` | actual latch/catch contact cycle |
| M02 | validated | `m02_fea.json` | physical insert qualification pending |
| M03 | validated | `m03_assembly.json`, `slicer_evidence.json` | none |

The strict command `python tools/em_evidence.py --strict` fails only for P03,
P05 and M01.

## P11 closure

Commit `99dfbaa` adds native pad and track connectivity to the P11 evidence.
The check uses actual track endpoints within 0.05 mm of the pad centre, not
net names alone.

| variant | R1.2 tracks | R1.3 tracks | J2.1 tracks | J2.2 tracks |
| --- | ---: | ---: | ---: | ---: |
| Kelvin | 1 | 1 | 1 | 1 |
| shared | 0 | 0 | 1 | 1 |

The Kelvin variant connects the shunt sense pads to J2 on `SENSE_P` and
`SENSE_N`. The shared counterexample leaves the shunt sense pads floating and
taps `FORCE_P` and `FORCE_N` at J2. The two ERC warnings in the shared variant
are recorded as expected defects with their reason. The connectivity check is
enforced by the evidence contract.

## M03 closure

Commit `b4f2d54` revises the SMA service opening and separates static fit from
assembly motion.

- The SMA opening now clears the full insertion height and the connector body
  width.
- Insertion and removal are sampled separately at +10, +5, +2 and 0 mm. Every
  sample has 0.0000 mm3 interference.
- Boss centres are extracted from the base STEP cylinders; board holes are read
  from the native board.
- The component model table matches J1, J2, R1, R2 and C1 to actual STEP
  solids. A missing-SMA fixture is detected.
- The worst-case underside gap is 0.20 mm against a documented 0.20 mm
  requirement. The lid clearance is 6.86 mm against a 3.0 mm requirement.
- The base, lid, obstructed base and G-code are regenerated with the revised
  geometry.

## M02 closure

Commit `7572d75` adds a three-dimensional lateral model and separates
structural validation from physical insert qualification.

- Axial CAX3 and lateral C3D4 models use the same PETG bulk estimate and insert
  engagement assumptions.
- The lateral model applies 50 N at the hole wall over the insert engagement
  length and fixes the base. The reaction equals the applied load within
  0.001%.
- Axial and lateral displacement and p99 stress changes meet the declared 5%
  and 10% mesh-convergence criteria.
- Pull-out, torque-out, installation durability and printed coupon force and
  retention are listed as physical pending. They are not software gates.

## Open gates

### P03

The 400 to 300 um slot S21 change was 0.0382. The refined run adds 200 and
150 um meshes, explicit domain margins, boundary sensitivity and declared
criteria: 0.01 linear |S21|, 0.02 linear |S11| and 0.1 dB penalty change. The
criteria are review thresholds, not product requirements. The gate stays
partial until the refined evidence passes.

### P05

The original model placed 35 um metal boxes on a 400 um mesh and lost every
conductor. The model now gives the metal sheets priority over the substrate
and uses explicit layer cells. Both variants complete and the unused-primitive
warning is gone. The 400 to 320 um refinement still changes Sdd21 by 11.48 dB,
and the solver reaches its maximum timesteps before the -30 dB end criterion.
The committed S-parameters are provisional. The gate stays blocked until the
via mesh and time-domain convergence meet the 1.0 dB criterion.

### M01

The bilinear CPS4 beam is still stiffer than the analytical slender-beam limit.
A small-displacement prismatic benchmark and a mesh study isolate the remaining
error. The rectangular-beam contact study is not the actual latch and catch
profile. The gate stays partial until the actual latch/catch contact model and
the full engagement/release cycle are committed.

## Reproduction

```powershell
python -m pytest -q
python tools/em_patterns.py
python tools/em_evidence.py
python tools/em_evidence.py --strict
python tools/validate_skills.py
```

Current expected result: 187 tests pass, the structural evidence check reports
0 errors, and the strict command fails for P03, P05 and M01.
