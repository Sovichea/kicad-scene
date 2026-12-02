# Electromechanical proof of concept

This directory contains the bounded electromechanical pattern library. It is
separate from the dependency-free `kicad_scene` package. Native KiCad files,
FreeCAD CAD and solver inputs remain the geometry authorities; STEP, STL and
G-code are exchange or manufacturing derivatives.

## Scope

Seven representative patterns were implemented before any library expansion:

| id | domain | pattern | native authority | evidence | gate |
| --- | --- | --- | --- | --- | --- |
| P01 | PCB | local versus remote decoupling | KiCad boards | ngspice with extracted trace R/L | validated |
| P03 | PCB | continuous versus slotted reference plane | KiCad boards | openEMS full-wave S-parameters | partial: slot mesh not converged |
| P05 | PCB | symmetric versus asymmetric differential via | KiCad boards | four-port openEMS model blocked | blocked |
| P11 | PCB | Kelvin versus shared-current shunt sensing | KiCad boards | ngspice with extracted copper resistance | partial: native connectivity pending |
| M01 | mechanical | cantilever snap-fit | FreeCAD solid and CalculiX model | nonlinear beam and contact | partial: formulation, contact cycle and mesh pending |
| M02 | mechanical | mounting boss and insert | FreeCAD solid and CalculiX model | axisymmetric axial load | partial: lateral and retention pending |
| M03 | electromechanical | populated PCB and enclosure | KiCad STEP, FreeCAD base/lid, slicer | exact BRep interference, assembly motion, G-code | blocked: insertion collisions |

## Commands

```powershell
# Discover optional tools and detect missing capabilities.
python tools/em_toolchain.py doctor --json
python tools/em_toolchain.py plan --profile structural

# Install only project-local tools that have pinned archives.
python tools/em_toolchain.py install --profile circuit --profile print --yes

# Validate pattern metadata and rebuild the compact index.
python tools/em_patterns.py --write-index

# Validate the evidence contract and committed evidence index.
python tools/em_evidence.py

# Completion gate; expected to fail while any pattern is partial or blocked.
python tools/em_evidence.py --strict

# Refresh contract fingerprints and the evidence index after regenerating evidence.
python tools/em_evidence.py --write-fingerprints --write-index

# Retrieve a compact pattern and optional geometry excerpt.
python tools/em_retrieve.py --mechanism decoupling --evidence
python tools/em_retrieve.py --material PETG --geometry

# Baseline smoke checks.
python tools/em_smoke.py
```

Pattern generation and evidence commands are recorded in each pattern's
`pattern.json`, `P01-REPORT.md`, `P03-REPORT.md`, `P05-REPORT.md`,
`P11-REPORT.md`, `M01-REPORT.md`, `M02-REPORT.md`, `M03-ASSEMBLY.md` and
`M03-SLICER.md`.

## Evidence classes

The reports explicitly distinguish:

1. observed geometry from native files;
2. analytical calculations;
3. simulations with assumed parameters;
4. simulations with extracted parameters;
5. physical coupon measurements;
6. complete product measurements.

No physical coupon or product measurement is claimed. P05 is blocked because
the openEMS model reported every signal and inner-plane box primitive as
unused; its reported S-parameters are not physical evidence. P03's slot mesh is
not converged (0.0382 S21 delta from 400 to 300 um), so its result is
provisional and mesh independence is not demonstrated. P11's shared variant has two expected ERC warnings from
intentionally unconnected shunt sense pads; native pad and force-tap
verification is pending. M01 uses CPE4 plane strain and a 0.4 mm indenter
stroke; the analytic limit, formulation, full contact cycle and mesh
convergence remain open. M02 uses bulk isotropic PETG estimates, and its
lateral loading and insert pull-out remain pending. M03's static fit is clean,
but the +10 mm and +5 mm insertion samples collide at 5.405 and 14.016 mm3, so
assembly motion is blocked. M03 has no ingress-protection, EMC, drop or thermal
certification.

## Layout

```text
electromechanical/
  generators/             shared KiCad schematic/board helpers
  lib/                    dependency-free board geometry and SVG evidence helpers
  patterns/pcb/           P01, P03, P05, P11 native projects and evidence
  patterns/mechanical/    M01, M02, M03 native CAD, FEA and slicer evidence
  patterns/index.json     deterministic compact retrieval index
  evidence-contract.json  versioned gates, checks, paths and fingerprints
  evidence-index.json     generated evidence summary
```

Large solver caches, field dumps, FEA scratch decks and downloaded tools stay
outside version control. See `.gitignore`.

## Stopping point

This is the seven-pattern proof of concept. The T0 evidence contract currently
validates only P01; P03, P11, M01 and M02 are partial, and P05 and M03 are
blocked. Do not expand to the broader PCB or mechanical pattern collection
until these gates are closed. The core scene engine remains read-only and
dependency-free.
