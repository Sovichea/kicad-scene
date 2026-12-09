# Experiment E3: native copper contact and scalability screening

## Decision and acceptance

Bounded proof of feasibility. Do not promote the solver or modify D3. Native coupon gates pass; the real-path and full-board gates fail. No new layout or electrical qualification is claimed. The frozen D3 board SHA-256 is `9ca4fd47d13679ecd03fe2909fb4e80b71221467d0e3596e2c93975cda542779` before and after. The experimental branch base is `d49dcb03017ef2a95532efd80c68cb91e3b41e25`. Core geometry/solver and E2 mesh Git blob hashes exactly match that remote revision. Production code unchanged.

## Method

Reuse the core native board loader, stored fills, polygon collector, via-barrel formula and sparse component solver, and the E2 conformal discretization. Independently inventory KiCad 10.0.8 pad/track/via metadata via pcbnew. Compare 80 selected native copper polygons (native inward tessellation error bound 0.1 um) against the core model. 708 copper-bearing pads, 2105 tracks and 487 vias match by ID; four native records are noncopper U7 pads. Two NPTH pads have declared but nonflashed copper; all vias flash on all six layers. Pad identity/net/position/size/drill/layer, track ID/net/layer/width, and via ID/net/position/span/diameter/drill are checked. The full-board track endpoint geometry is not independently compared here. Sampled max Hausdorff discrepancy 0.271082 um, max relative area difference 0.0753373%.

Use selected native polygons for the bounded fixtures; extract circular drill polygon from the independently size/position-checked core via model. Require positive-area trace-to-pad/annulus overlap, actual positive-length pad boundary coverage, full drill-ring mesh edge coverage, no overlapping contact groups. Cut pad areas from the sheet domain and impose ideal equipotential pad boundaries. Collapse ring nodes, couple outer layers using the existing lumped barrel formula. No nearest-node snap. Reuse E2 current and energy balance checks; topology from triangle incidence plus explicit barrels. Assumed 35 um copper, 25 um plating, 58 MS/m, full 1.6 mm barrel length. No actual physical stackup or capacitor parasitics supplied. Inner copper layers, planes and parallel branches are intentionally excluded from each real path. These are not access or loop resistance measurements of the full D3 board.

## Results

Native coupon: 4 mm gap between ideal rectangular pad edges, width .102 mm, analytic 19.3180720564 mOhm; match all modes. Native two-layer track/via fixture converges from 19.52556 to 19.53946 mOhm between refinement 2 and 3, with 1.53916957 mOhm idealized barrel resistance. Same-net 30 um copper gap disconnected at all four refinements in all modes. Native via path result is a convergence test, not a closed-form analytical benchmark for spreading. E2 qualified the idealized barrel separately.

Real D3: eight trace-only paths (C9, C16, C19, C25 power and ground) from E1's existing path auditor. Three runs: unmodified coordinates, 1 nm precision grid in translated coordinates, and local translation without precision rounding. Same 0/1/2/3 uniform refinements. Unmodified geometry gives 8/8 connected at level 0, but only 3/8 complete at level 3. Local translation and the grid correction each pass 3/8 at level 3, with two additional cases relative to raw. Total 5/8 reach level 3 in at least one mode and meet the 1 mOhm last-step difference gate. C9 ground, C16 ground, C19 power fail. The fine mesh hits degenerate triangles; the grid correction rejects five paths because boundary Hausdorff displacement exceeds 2 nm (thin overlay slivers disappear, about 6.834 um boundary excursion even though the area change is tiny). No slivers were silently removed. Where both modes succeed C25 power agrees closely. The full selected-path gate fails. See summary.json for each refinement and rejection reason; full results and inventories are in the separate evidence bundle.

Full-board complexity screen uses the existing core union collector for +3V3/GND, with stored filled polygons and pad/via/track shapes, **before drill cuts and electrode partitioning**. Counts polygon-boundary triangulation (no Steiner points), not an actual completed mesh. 255,178 estimated base triangles across 12 net/layer domains; 4,082,848 at uniform refinement 2; 16,331,392 at refinement 3. This greatly exceeds the E2 250,000-triangle per-domain cap on several domains. No full-board solve attempted; adaptive quality meshing and native multilayer contact topology need further engineering. Full DC/AC qualification remains false. No ngspice run.

12 E3 tests + 10 E2 tests + 12 core PDN tests pass (34 total). All three run JSONs byte-identical on repeat with PYTHONHASHSEED=19 in this environment. Native inventory is bound to the PCB hash; coupon fixture is checked in and its generator provided. No full repository CI run. Raw D3 geometry and full native design archives stay outside Git; no restricted ST geometry included.

## Reproduce

Use KiCad 10.0.8 bundled Python/pcbnew to inventory the checked-in coupon and D3. Provide the D3 frozen board and E1 trace audit JSON (from previous evidence packages). The E2 implementation is reused, not copied. Python dependencies as in E2 (Shapely 2.1+, NumPy, SciPy, pytest).

```sh
export PYTHONPATH=/path/to/core/src:../e2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
# Native pcbnew Python executable (not system Python)
$KICAD_PYTHON native_inventory.py coupon.kicad_pcb coupon-native-recheck.json
$KICAD_PYTHON native_inventory.py "$D3" d3-native.json selection.json
python run_e3.py coupon.kicad_pcb coupon-native.json "$D3" d3-native.json "$E1_TRACE" raw-results.json
python run_e3.py coupon.kicad_pcb coupon-native.json "$D3" d3-native.json "$E1_TRACE" grid-results.json --grid-mm 0.000001
python run_e3.py coupon.kicad_pcb coupon-native.json "$D3" d3-native.json "$E1_TRACE" local-results.json --local-origin
python -m pytest -q test_e3.py ../e2/test_e2.py /path/to/core/tests/test_pdn.py
```

The next decision is whether to productize a robust adaptive native electrical analysis backend as a separate R&D effort or freeze this feasibility study and return to PCB design using conservative explicit route-topology objectives. Do not iterate more global uniform mesh levels, claim PI qualification, or modify D3 based on these numbers.
