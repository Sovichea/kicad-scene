# Experiment E2: geometry-conformal DC screening

## Decision

Qualify a bounded synthetic thin-sheet discretization experiment before any further board-level electrical optimization. E1 failed its 1 mΩ convergence criterion. The C and D3 native PCBs remain byte-identical to E1. No native board is rerouted or modified. Production source remains unchanged; the probe reuses the existing sparse DC component solver, barrel resistance formula, and Shapely geometry infrastructure.

## Method

Compare production raster `build_mesh` against a constrained-Delaunay triangular sheet model. For each triangle, assemble the linear Galerkin stiffness using conductivity times copper thickness. Refine by edge midpoints; require exact domain coverage and consistent element connectivity. Explicit boundary electrodes must be covered by mesh edges, rather than snapped to nearby copper. A fixed 1 mV potential difference measures current and resistance. The existing solver is reused. Independently check conservation and power balance. The raster comparison uses the same synthetic copper polygons with electrode-overlapping cell contacts (not its ordinary pad snapping). Grid phase shifts by 0.027 mm. Both methods use 58 MS/m, 35 µm copper, 20 °C. These are assumed coupon parameters, not verified manufacturing specifications.

## Results

A 4 mm x 0.102 mm uniform strip has analytical resistance 19.3180720564 mΩ. At 0.04 mm raster cell size, relative error ranges across two phases: 0° and 90° 4.04–5.40%, 30° 31.51–31.65%, 45° 29.91–31.33%. The conformal strip result is essentially exact for all four angles and three refinement levels, as expected for a linear solution with ideal end electrodes. At coarser raster resolution the results include unresolved electrodes and errors above 300%. This does not imply that all production PDN estimates have these errors.

| Fixture | Analytical (mΩ) | Finest conformal (mΩ) | Relative error |
|---|---:|---:|---:|
| Annular radial sheet, radii 0.2 and 1.0 mm | 0.1261823 | 0.1259861 | 0.1555% |
| Ideal two-layer radial sheets + barrel | 1.7915341 | 1.7911417 | 0.0219% |
| Barrel alone (core formula) | 1.5391696 | 1.5391696 | floating-point rounding |

The annulus uses 128-segment polygon circles. The radial analytical solution is ln(b/a)/(2*pi*sigma*t). Finest annulus mesh has 65,536 triangles, 34,816 nodes. The ideal coupled coupon uses two radial sheets with equipotential inner-ring contacts connected by a lumped 1.6 mm barrel (0.2032 mm drill, 25 µm plating); finest mesh has 131,072 triangles and 65,538 reduced nodes. It checks coupling and the barrel formula, not native contact extraction or real via spreading. All 8 synthetic acceptance gates passed (see qualification.json for exact individual gate results); the full-board gate remains false. The 0.03 mm same-net gap is disconnected in the conformal mesh; raster incorrectly connects it at 0.25, 0.125 and 0.04 mm, is unresolved at 0.08 mm and resolves the gap at 0.02 and 0.01 mm. The core terminal primitive can snap an off-copper point to a same-net cell; the conformal boundary fixture rejects missing and partial electrodes. These are controlled synthetic observations, not evidence of native board shorts.

10 focused tests and 12 existing PDN tests passed. Repeat benchmark output byte-identical with PYTHONHASHSEED=19 in the same environment. Existing local core geometry and solver blobs match the remote experimental branch at 22acec440a2ad7a74f998695d0f43603dbef0a85 (`cd71ae44af5c40ab5e340a6c7b3d4b43aa4328f1`, `4ce5e194be5cd2e3887dfa2a1bcfee65099cfd30`). Local archive is not a full new clone. No full CI run. Board SHA-256: C `9eb9be4f3d3350fbbec298d028abb2e126677f2ac9fac4804a7c917803575d03`; D3 `9ca4fd47d13679ecd03fe2909fb4e80b71221467d0e3596e2c93975cda542779`. No restricted vendor geometry included.

## Reproduction

With the core source on PYTHONPATH and Shapely 2.1+ (GEOS constrained triangulation support), NumPy, SciPy, pytest:

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python benchmarks.py qualification.json
PYTHONHASHSEED=19 python benchmarks.py qualification-repeat.json
cmp qualification.json qualification-repeat.json
python -m pytest -q test_e2.py
python -m pytest -q /path/to/core/tests/test_pdn.py
sha256sum -c SHA256SUMS
```

Environment and numerical output are recorded in qualification.json. Test log runtimes can vary. No ngspice simulation has been performed; circuit simulation alone does not qualify board parasitic extraction.

## Limitations and next gate

This is a synthetic proof of feasibility, not a replacement production PDN solver. Uniform refinement has a hard triangle budget and no adaptive mesh quality guarantee. Native polygon union, layer/net separation, verified pad-area and annular barrel contact extraction, numerical conditioning, mesh scalability, and board-level convergence need qualification. Native full-board or local-window resistance and AC power integrity remain unqualified. E3 should validate real pad/via contacts on a small extracted native fixture and compare bounded refinement against independently known test cases before applying the method to D3. Obtain actual stackup and capacitor parasitics before any PI-driven layout acceptance. Do not modify copper until the objective is qualified.
