# Equal outer-layer routing policy

## Scope

Implement the user's latest routing preference in the existing V3 experimental backend. Keep the same 93 footprints and V3 local trial routes/reserved vias, and reroute the remaining board. No change to native CT200h or kicad-scene core. This is a controlled layer-policy comparison, not the proposed full hierarchy-aware V4 floorplanner.

## Implementation

- F.Cu and B.Cu have equal base cost (1.00). In2.Cu has higher base cost (1.65); transitions involving In2 also incur an additional 12 grid-step units. In1.Cu remains a protected reference in this experiment. No route on In1 was attempted.
- Cost inputs are validated from layer_policy.json. A* expands permitted layers together with heading-aware bend and via costs. Endpoint ranking and repair use the identical scoring model; a plated contact can access any permitted layer. Net-specific front-only and outer-only permissions remain enforced. These are optimization weights, not physical EMC limits. No claim of global optimality; the A* search is bounded and routes are committed sequentially.
- Preserve local trial API compatibility; the old route entry point uses the equal-cost defaults. The existing front-only fixture exercises this entry point. The full-board Python backend calls route_with_policy with explicit cost data.

## Measured comparison (Linux container, no KiCad)

| Metric | V3 baseline | Revised policy |
|---|---:|---:|
| F.Cu length mm | 567.846 | 554.894 |
| B.Cu length mm | 280.275 | 291.367 |
| In2.Cu length mm | 3.709 | 7.071 |
| In1.Cu length mm | 0 | 0 |
| Total length mm | 851.83 | 853.33 |
| Segments | 573 | 578 |
| Vias | 161 | 166 |
| Non-ground links | 129/134 | 129/134 |
| Ground terminals attached | 99/103 | 100/103 |
| New modeled clearance violations | 0 | 0 |
| New modeled hole, edge, overlap or movable courtyard violations | 0 | 0 |
| In2 incremental track void mm2 | 1.243 | 2.700 |
| Connected ground-plane regions (In1/In2) | 1/1 | 1/1 |
| Critical B.Cu centerline intersection with In2 track void mm | 0 | 0 |

U1.2 ground is now attached. Five non-ground links and three ground attachments remain unresolved. Two In2 power trace segments and one GNSS_RUN_N segment were generated. No native ERC/DRC, RF, PDN, EMC, thermal, manufacturing or physical validation was performed. The increase in In2 use and vias is a measured tradeoff, not necessarily an engineering improvement. Five source-pad envelope clearance issues and one fixed bounding-box overlap persist. Full board candidate is not release-ready. Placement group cohesion and relocation of non-critical resistors, joint block optimization, and general In1 exceptions remain future work.

## Reproduction

Linux C++ compiler and Python with NumPy, SciPy, Shapely >=2. From this experiment directory:

```sh
g++ -O3 -shared -fPIC router.cpp -o router.so
python -m unittest -v test_layer_policy.py test_escape.py
````

11 tests passed locally: seven new policy regressions and four existing fixture regressions. They exercise outer symmetry, secondary fallback, permissions, configurable costs and shared scoring. For full board reproduction, copy the updated sources and config into the V3 full archive directory, retaining the V3 placement.json and escape_report.json (do not recompute placement for the controlled comparison), then rebuild router.so and run apply_plan.py, audit.py, repair.py, fill_planes.py, audit.py, finish.py, make_viewer.py. Use updated viewer from the delivered archive; browser controls and data counts passed Chromium in-memory HTML tests. Direct file:// loading in the test environment was blocked by administrator policy, so the test loaded HTML content in memory. Do not treat that as a viewer failure. Recheck audit results if any inputs change.

## Stop condition

Layer-cost change and local regressions demonstrated. Do not chase arbitrary via or segment counts. Next major experiment should use native schematic sheet membership, locked anchors, coherent group placement, function-specific proximity, reserved fanout corridors, and block-local route trials. This refinement does not implement those broader features.
