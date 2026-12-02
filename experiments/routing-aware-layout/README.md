# Routing-aware CT200h experiment V3

Standalone research branch. Source PCB revision ff67019d3ece50f9f83f6afc1f8d4b627c92ecb7; V2 is the comparison baseline. No KiCad executable, native write, or production DRC. Keep the dependency-free scene core and electromechanical stabilization separate.

## Implementation

- Enumerate legal local placements and align connected pad centers, rather than component centers. Preserve fixed footprints. The bounded search tests 30 feasible placements using a deterministic seed.
- Trial-route the real CC1101 oscillator, local supply and bias connections. Try straight/octilinear paths first, then heading-sensitive A* on a local crop. Allocate five distinct signal/ground via sites with pad, trace and drill clearance checks. Rank fewer failures before path length and alignment cost. Replay selected trial geometry and reserved via escapes before global routing; independently audit the final copper. R13 was already vertically aligned in V2; keep that alignment.
- Selected moves (mm): Y1 (62.0,78.1) to (62.6,75.5), C21 (65.1,79.5) to (63.98,80.2) rotated one quarter turn relative to extracted source, C22 (61.6,81.4) to (61.4,79.6), C26 (63.3,80.95) to (63,78.3) rotated two quarter turns. C26 supply trace is longer, about 5.5 mm; this is a compromise candidate, not validated bypass performance.
- Maintain L2 reference, allow selective L3 routing. Solid-connect geometric inner-plane proxies, not production copper pours.

## Measured local and whole-board results

| Metric | V2 | V3 |
|---|---:|---:|
| Local failed trials | 1 | 0 |
| Local reserved escape vias | 5 | 5 |
| Alignment error (sum mm) | 5.27 | 1.20 |
| Non-ground geometric links | 130/134 | 129/134 |
| Ground terminal attachments | 99/103 | 99/103 |
| Segments | 575 | 573 |
| Vias | 168 | 161 |
| Routed length (mm) | 863.89 | 851.83 |
| New modeled copper, drill, edge or movable courtyard violations | 0 | 0 |
| In2 route length (mm) | 8.588 | 3.709 |
| In2 incremental track void (mm2) | 2.960 | 1.243 |

Oscillator net 5 closed in V3. New GNSS_TXD net 20 has two unjoined links; other opens remain JTAG_STRAP, GNSS_RXD, STATUS_BOOT and four ground terminals. The full-board candidate is not an improvement on connectivity; do not promote it over V2. The trial length is 22.5081 mm for six successful local links vs 9.8672 mm for five successful V2 links (not directly comparable). TPMS matching/feed length unchanged at 18.618 mm. Both model ground planes have one connected region; no new critical B.Cu centerline intersection with In2 track voids. Five source-pad envelope clearances and a fixed H1/J1 envelope overlap remain. No validated crystal startup, decoupling impedance, RF, EMC, differential routing, current or mechanical performance. More general routing-aware optimization should add per-function electrical length/loop budgets and negotiated global reroute with rollback.

## Reproduce local fixture

Linux, Python with NumPy and Shapely >=2, C++ compiler. Fixture contains actual extracted local pad envelopes and board courtyard bounds, not a full board or native schematic. No vendor tools required.

```sh
g++ -O3 -shared -fPIC router.cpp -o router.so
python escape_placement.py --fixture local_fixture.txt
python -m unittest -v test_escape.py
```

The fixture-only report matched the full-input local report exactly in this environment. Four regression tests passed. Do not feed fixture placement into the global router. For the whole-board run, the full downloaded experiment bundle includes the previous V2 baseline candidate, original geometry and all supporting scripts. Run `python escape_placement.py` without `--fixture`, `python apply_plan.py`, `python audit.py`, `python repair.py`, `python fill_planes.py`, `python audit.py`, `python finish.py`, `python make_viewer.py`. `candidate.json` and `audit.json` are final generated full-board evidence. Rebuild router.so from source; binaries are not committed. The local planner and replay adapter are isolated from core and use the prior experimental routing backend. No merge to main until user reviews the PoC. Stop at the demonstrated local feasibility result rather than forcing a production board.

The branch contains the independently reproducible local fixture, local planner, C++ kernel, and integration adapter. The full-board V2 input and remaining backend/viewer files are distributed in the V3 experiment archive, not required for fixture-only tests. Do not run the integration adapter without the full experiment archive.


## Layer-policy refinement (after V3)

See [LAYER-POLICY.md](LAYER-POLICY.md) for the equal outer-layer routing cost fix and controlled CT200h rerun. The V3 table above is historical evidence. The added `route.py` and `repair.py` share the configured cost model; the full-board geometry and remaining support files are supplied in the updated experiment archive. This branch is still an experimental research branch, not a production PCB writer.


## V4 hierarchy-aware experiment

[V4.md](V4.md) supersedes the V3-only reproduction instructions above for the new candidate. The six native schematic-sheet memberships, full compact geometry fixture, group intent, staged router, viewer, tests and measured evidence are now included in this directory. Follow the V4 reproduction commands and keep the production engine separate. Generated layout files are experimental and not fabrication-ready.
