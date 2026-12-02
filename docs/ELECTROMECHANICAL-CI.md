# Electromechanical CI and release commands

The ordinary test job remains dependency-free. Optional native, CAD, solver and
slicer commands are documented here and are not mandatory for the core
package.

## Lightweight CI

```bash
python tools/validate_skills.py
python tools/em_patterns.py
python tools/em_evidence.py
python tools/em_toolchain.py doctor --profile review --json
python tools/em_retrieve.py --mechanism decoupling --evidence
python -m pytest -q
python -m kicad_scene --help
```

These checks validate skill coverage, pattern metadata, the evidence contract,
the review profile and the existing scene engine. They do not require KiCad,
FreeCAD, openEMS, ngspice, CalculiX or a slicer.

## Evidence contract and completion gate

`electromechanical/evidence-contract.json` declares the required checks,
native report counts, expected defects, evidence classes, input paths and
fingerprints for each pattern. `electromechanical/evidence-index.json` is the
committed summary.

```powershell
# Structural validation: honest partial and blocked patterns are allowed.
python tools/em_evidence.py

# Completion gate: fails while any pattern is partial or blocked.
python tools/em_evidence.py --strict

# Refresh the contract fingerprints and index after regenerating evidence.
python tools/em_evidence.py --write-fingerprints --write-index
```

The current gates are P01 validated; P03, P11, M01 and M02 partial; P05 and M03
blocked. The strict command is expected to fail until those gates close.

## Native KiCad checks

```powershell
$kc = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
& $kc sch erc --format json -o outputs/p01-erc.json electromechanical/patterns/pcb/P01-decoupling/design/local/p01_local.kicad_sch
& $kc pcb drc --format json -o outputs/p01-drc.json electromechanical/patterns/pcb/P01-decoupling/design/local/p01_local.kicad_pcb
python -m kicad_scene build electromechanical/patterns/pcb/P01-decoupling/design/local/p01_local.kicad_pcb -o outputs/p01-scene
```

Repeat for P03, P05, P11 and M03. Each pattern's `pattern.json` records the
native files and expected result.

## Circuit simulation

```powershell
python tools/em_toolchain.py install --profile circuit --yes
python electromechanical/patterns/pcb/P01-decoupling/evidence.py
python electromechanical/patterns/pcb/P11-kelvin-sensing/evidence.py
```

The reports and JSON evidence are written under each pattern's `evidence/`
directory.

## Electromagnetic simulation

```powershell
python tools/em_toolchain.py install --profile em --yes
$env:CSXCAD_INSTALL_PATH = "$PWD/outputs/toolchain/openems/0.37.0/openEMS"
& "outputs/toolchain/openems/venv/Scripts/python.exe" electromechanical/patterns/pcb/P03-reference-plane/evidence.py
& "outputs/toolchain/openems/venv/Scripts/python.exe" electromechanical/patterns/pcb/P05-differential-transition/evidence.py
```

Large field dumps are not retained. The committed CSV and JSON files are the
solver outputs used by the reports.

## Structural simulation

```powershell
python tools/em_toolchain.py install --profile structural --yes
python electromechanical/patterns/mechanical/M01-snap-fit/fea_compare.py
python electromechanical/patterns/mechanical/M02-boss/fea_axisymmetric.py
```

M01 uses 2D plane-stress CPE4 elements with nonlinear contact. M02 uses
axisymmetric CAX3 elements. Generated `.frd`, `.dat`, `.12d`, `.inp` and `.geo`
scratch files are ignored.

## Mechanical CAD and assembly

```powershell
& "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" electromechanical/patterns/mechanical/M01-snap-fit/generate_cad.py
& "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" electromechanical/patterns/mechanical/M02-boss/generate_cad.py
& "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" electromechanical/patterns/mechanical/M03-integrated-enclosure/generate_pcb.py
& "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" electromechanical/patterns/mechanical/M03-integrated-enclosure/generate_enclosure.py
& "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" electromechanical/patterns/mechanical/M03-integrated-enclosure/assembly_check.py
```

The M03 assembly check imports the native KiCad STEP, compares at least three
non-collinear landmarks, runs exact BRep boolean interference, checks the USB
plug envelope, checks assembly motion and evaluates offset, mirror, missing
model and obstruction fixtures.

## Print slicing

```powershell
python electromechanical/patterns/mechanical/M03-integrated-enclosure/slicer_check.py
```

The command uses the project-local PrusaSlicer and the committed PETG profile.
It writes actual G-code and a compact machine-readable report.

## Checkpoint status

| phase | status | evidence |
| --- | --- | --- |
| M0 baseline | passed | 171 baseline tests, 19 skills, 259 topics, 25 indexes |
| T0 evidence contract | partial | 187 tests; P01 validated, other gates open |
| M1 toolchain | passed on Windows | all profiles ready; smoke RC, CAD and cantilever |
| M2 interface | partial | M03 static fit and negative fixtures pass; assembly motion blocked |
| M3 pattern format | partial | all seven patterns present; P05 full-wave model is blocked |
| M4 PCB simulations | partial | P01 validated; P03 mesh independence and P11 native connectivity pending; P05 blocked |
| M5 mechanical PoC | partial | M01 formulation and contact cycle pending; M02 lateral and retention pending; M03 assembly motion blocked |
| M6 evidence | partial | versioned contract, fingerprints and negative tests; only P01 meets all checks |
| M7 retrieval | passed | deterministic index and compact queries |
| M8 benchmark | deferred | fixtures and scoring schema only |
| M9 CI | passed for lightweight checks | strict completion command fails as expected |

Do not mark a deferred or pending item as passed.
