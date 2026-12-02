# Electromechanical T0 baseline and evidence contract

This page records the T0 work from
[the stabilization instructions](ELECTROMECHANICAL-STABILIZATION-INSTRUCTIONS.md)
at starting revision `4e4737d`. T0 reproduced the existing state, added the
missing native reports, and replaced free-text validation with a versioned,
fail-closed evidence contract. It did not add patterns or change the core scene
engine.

## Environment

| item | value |
| --- | --- |
| OS | Windows 11, 10.0.26300, x64 |
| Python | 3.12.10 |
| KiCad CLI and pcbnew | 10.0.8 |
| FreeCAD | 1.1.4 |
| Gmsh | 4.15.0 |
| CalculiX | 2.22 |
| ngspice | 47 |
| openEMS and CSXCAD | 0.37.0 and 0.7.0 |
| PrusaSlicer | 2.9.7 |
| revision | `4e4737d` |

`python tools/em_toolchain.py doctor --json` reported every profile ready on
this host: review, electronics, mechanical, print, circuit, em and structural.

## Baseline commands

Run from the repository root:

```powershell
python -m pytest -q
python tools/validate_skills.py
python tools/em_patterns.py
python tools/em_evidence.py
python tools/em_retrieve.py --mechanism decoupling --evidence
python tools/em_toolchain.py doctor --json
python tools/em_smoke.py
```

Baseline results before the T0 tests were added:

| check | result |
| --- | --- |
| unit suite | 171 passed, 8 subtests |
| skills | 19 skills, 259 topics, 25 indexes, 0 errors |
| pattern metadata | 7 patterns, 0 errors |
| evidence metadata | 7 records, 0 errors |
| retrieval | deterministic P01 result |
| toolchain doctor | all profiles ready on this host |
| smoke RC | tau error 0.732% against 1 us |
| smoke CAD | 6000 mm3 exact |
| smoke cantilever | 0.356 mm against 0.4 mm, 11.0% difference |

## Findings

The baseline checks were green, but they did not prove the engineering claims.

- Native ERC reports were missing for the P01 remote variant, both P03
  variants, both P05 variants and the P11 shared variant. They were generated
  with KiCad 10.0.8. All reported zero violations except the P11 shared
  variant, which reported two `isolated_pin_label` warnings for `SENSE_P` and
  `SENSE_N`. Those are the intentionally unconnected shunt sense pads in the
  shared-current counterexample. The pattern now records them as expected
  defects and no longer claims a blanket zero ERC result.
- P03's own limitation says the coarse slot mesh is not converged. The 400 to
  300 um S21 change is 0.0382, and mesh independence has not been demonstrated.
  The gate is partial, not validated.
- P05 remains blocked. The model reported every signal and inner-plane
  primitive as unused, the asymmetric variant did not complete, and the
  reported S-parameters are not physical evidence.
- P11's DC comparison and temperature sensitivity are reproducible, but the
  dedicated Kelvin pads and force-path taps have not been checked from native
  connectivity. The gate is partial.
- M01 uses CPE4 plane strain, a 0.4 mm indenter stroke and no committed mesh
  convergence study. The FE force is 23 to 28% above the slender-beam limit and
  the difference is not reconciled. The gate is partial.
- M02 is axisymmetric only. Lateral loading and insert retention are pending.
  The axial displacement change is about 1.4% between the 0.8 mm and 0.5 mm
  meshes, but no acceptance threshold is declared.
- M03's static assembly has zero interference. The sampled insertion motion
  still collides by 5.405 mm3 at +10 mm and 14.016 mm3 at +5 mm. The previous
  pass gate omitted assembly motion. The gate is blocked.
- P01 has complete native reports, AC and transient convergence, and
  independent analytical checks. It is the only validated pattern. Its R and L
  values are geometry-derived estimates, not a complete loop extraction.

## Contract

[The evidence contract](../electromechanical/evidence-contract.json) uses schema
`em-evidence-contract/1`. For each pattern it declares:

- the gate status;
- the required checks;
- the native report paths and expected collection counts;
- expected ERC defects with a reason;
- evidence classes and required evidence keys;
- numerical assertions and CAD or assembly checks;
- the input paths and SHA-256 fingerprint.

[The evidence index](../electromechanical/evidence-index.json) is generated from
the contract and committed. `tools/em_evidence.py` validates the contract,
pattern status, report collections, expected defects, finite numbers, evidence
paths, input fingerprints and the committed index. `tools/em_patterns.py`
rejects a pattern status that disagrees with its validation status.

Fingerprints use `sha256-normalized-text-v2`. Paths are repository-relative
POSIX paths, native and simulation input directories are traversed recursively,
JSON inputs are canonicalized, and text inputs are hashed with LF line endings.
This makes a Windows CRLF checkout and a Linux LF checkout produce the same
fingerprint. Binary inputs are hashed as bytes.

Structural validation allows honest partial and blocked states. The strict
completion command requires every pattern to be validated.

## Gates at T0 close

These are the gates recorded at the end of T0. Later closures are recorded in
[the gate status](ELECTROMECHANICAL-GATE-STATUS.md).

| pattern | gate | open mandatory checks |
| --- | --- | --- |
| P01 | validated | none |
| P03 | partial | full-wave convergence and boundary sensitivity |
| P05 | blocked | four-port model construction and convergence |
| P11 | partial | native pad and force-tap connectivity |
| M01 | partial | analytic limit, formulation, contact cycle and mesh convergence |
| M02 | partial | axial convergence threshold, lateral load and insert retention |
| M03 | blocked | collision-free insertion and removal motion |

## Verification

```powershell
python -m pytest -q
python tools/em_evidence.py
python tools/em_evidence.py --strict
python tools/em_patterns.py
python tools/validate_skills.py
```

| check | result |
| --- | --- |
| unit suite | 187 passed, 8 subtests |
| evidence contract | 0 structural errors |
| strict completion at T0 | 6 expected failures: P03, P05, P11, M01, M02, M03 |
| pattern metadata | 7 patterns, 0 errors |
| skills | 19 skills, 259 topics, 25 indexes, 0 errors |

After regenerating evidence, refresh the contract and index with:

```powershell
python tools/em_evidence.py --write-fingerprints --write-index
```

## Limitations and next step

T0 closes the validation contract, not the engineering gaps. The strict gate is
expected to fail until T1 through T7 are complete. The next step is T1,
fresh-machine bootstrap across the declared supported platforms. P05 remains
the first hard engineering blocker, followed by the M03 assembly motion.
