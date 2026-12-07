# Benchmark

> Historical evidence: measurements and commands referring to the retired original radio or experiments apply to the [archived revision](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef), not the current demo layouts. Use `kicad-scene generate all demo/<name>` for current demo generation; `tools/build_demo.py` remains the shared builder.

## Deterministic query benchmark

Command:

```powershell
python tools/benchmark_queries.py --repeat 10 --output outputs/benchmark
```

The report is written to `outputs/benchmark/query-benchmark.json` and `.md`.
Engine and formatter timing is untraced. Peak Python memory is measured in a
separate traced run so tracing overhead does not inflate the reported time.
Each surface records the median and 95th percentile, output size and estimated
tokens; space records checked/returned candidates and probe/suggest record
evaluation counts. Input SHA-256 fingerprints are stored beside each design.

Measured on Windows 11, Python 3.12.10, KiCad 10.0.8, 22 logical CPUs, 15.4 GB
RAM, revision `d63e585` with the release documentation:

| design | surface | median s | p95 s | peak bytes | chars | est tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| BRD4270B (1,558 items) | lint | 0.558 | 0.594 | 106,592 | 426 | 107 |
| BRD4270B | zoom around U1 | 0.0026 | 0.0036 | 26,640 | 7,249 | 1,812 |
| BRD4270B | nearest U1, F.Cu, 5 | 0.0233 | 0.0282 | 62,088 | 309 | 77 |
| BRD4270B | distance C12/C13 | 0.000019 | 0.000053 | 777 | 136 | 34 |
| BRD4270B | space U1, 2×1 mm | 4.003 | 4.404 | 127,864 | 417 | 104 |
| BRD4270B | probe U1 at (55,40), 90° | 0.524 | 0.538 | 4,165,160 | 1,647 | 412 |
| BRD4270B | cold CLI lint | 0.768 | 0.804 | – | 407 | 102 |
| BRD4270B | cold CLI nearest | 1.308 | 1.353 | – | 310 | 78 |
| suggestion fixture (10 items) | suggest, 3 candidates | 0.040 | 0.045 | 68,374 | 243 | 61 |

Repeated runs on the same machine varied: space 3.27–4.00 s, probe
0.51–0.92 s, suggest 0.02–0.04 s. The medians and p95 are recorded per run;
treat sub-10 ms differences as noise. The space query checked 1,024 candidate
cells and returned 5. The probe evaluated 30 finding changes. The suggestion
run checked 13 offsets and returned 3 native-validated candidates.

Source fingerprints:

| design | bytes | SHA-256 |
| --- | ---: | --- |
| `demo/brd4270b/brd4270b.kicad_pcb` | 630,717 | `9d8c654970a7986c98d931ac93db3e9b2f1295103418e7d4b6ca60f9b17687c2` |
| `tests/fixtures/suggest/suggest.kicad_pcb` | 1,626 | `135cbfcfea7a0240977ecdf1e5c90505c3edb6cf0a7daecb3077a44c9c2a31fb` |


## Standalone DRC and zone fill cost

Measured on Windows 11, Python 3.12.10, Shapely 2.2.0 and KiCad 10.0.8.
`tools/benchmark_standalone_drc.py` records phase timing and peak memory.
Traced numbers include `tracemalloc` overhead; untraced numbers are the normal
CLI figures.

| design | pads | tracks | vias | zones | findings |
| --- | ---: | ---: | ---: | ---: | ---: |
| BRD4270B | 212 | 463 | 80 | 4 | 0 |
| buck converter | 44 | 41 | 9 | 1 | 0 |

BRD4270B phases:

| phase | seconds |
| --- | ---: |
| parse and canonical model | 0.98 |
| constraint resolution | 0.001 |
| physical connectivity | 0.30 |
| DRC total (including parse) | 3.88 |
| zone fill | 8.80 |
| native serialization | 6.14 |
| peak traced memory | 23.3 MB |

Buck converter phases:

| phase | seconds |
| --- | ---: |
| parse and canonical model | 0.026 |
| constraint resolution | 0.001 |
| physical connectivity | 0.033 |
| DRC total | 0.20 |
| zone fill | 0.030 |
| native serialization | 0.005 |
| peak traced memory | 1.4 MB |

Untraced CLI runs: BRD4270B stored-fill DRC is about 2.7 s warm; the buck
converter DRC is about 0.6 s including process startup. The hole-to-copper
check now indexes copper with an STRtree instead of testing every hole against
every copper object. That single targeted change reduced traced BRD DRC from
about 18 s to 3.9 s without changing findings.

Zone-hole fracturing during serialization and zone fill remain the larger
phase costs. Peak memory is small enough for repeated local runs.

## Routing performance

Measured on the compact-radio board with the same placement, search budgets and
constraints. The promoted implementation resolves the manufacturer bundle before
routing; the historical experiment used its original intent only.

| implementation | seconds | status | tracks | vias | links |
| --- | ---: | --- | ---: | ---: | ---: |
| historical experiment | 827.7 | accepted | 331 | 113 | 154 / 154 |
| production routing | 537.8 | accepted | 330 | 113 | 154 / 154 |

The production path is about 35% faster on this input. The one-track difference
is a candidate-choice change after applying the resolved constraints. The
electrical result is unchanged: all required links are joined with zero shorts.

The wheel is 226.7 KiB and includes the C++ kernel source. Native kernel startup
is a one-time cache build; subsequent loads use the cached shared library. The
Python fallback is intended for small fixtures and machines without a compiler.

## S7 performance decision

The same measurement script was run against baseline `3223263` and the current
tree on the same machine, input and rule set. Ten repetitions, untraced timing:

| surface | baseline median s | current median s | change |
| --- | ---: | ---: | ---: |
| lint | 0.544 | 0.535 | −1.7% |
| zoom | 0.0019 | 0.0021 | +10% (0.2 ms) |
| nearest | 0.0071 | 0.0225 | +216% |
| distance | 0.000018 | 0.000018 | 0% |
| space | 0.870 | 3.824 | +339% |
| probe | 0.920 | 0.885 | −3.8% |

**Decision: do not optimize before this release.**

- The review workflow (`lint`, `zoom`, `probe`, `distance`) is unchanged within
  noise. The 20% V7 target applies to that workflow.
- The extra `nearest` and `space` time is the direct cost of the S1 correctness
  fix. The old identity rule treated every child of the target and every object
  inside a footprint box as the same object, so `space` skipped the target's
  own pads and `nearest` hid real zero-distance neighbours. Restoring those
  comparisons is required for correct results.
- The absolute cost remains acceptable for an interactive query: nearest is
  28 ms p95 and space is 4.4 s p95 on a dense 1,558-item board. Space output is
  104 estimated tokens.
- A future optimization should target `dist_poly_poly` with a distance limit
  and early rejection, or index candidate cells away from the target. It is
  deferred because no release target is missed and the geometry change would
  need its own parity evidence.

## Probe parity

`tools/probe_parity.py` applies the same transformation to a temporary KiCad
file, reloads it, lints it, and compares item geometry, selected metadata,
finding rules, severity, measurements, and review classification.

```powershell
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py `
    --project demo/brd4270b/brd4270b.kicad_pro --matrix `
    --output outputs/probe-parity.json
```

| transformation | result |
| --- | --- |
| PCB footprint translate | pass |
| PCB footprint rotate | pass |
| PCB footprint text translate | pass |
| PCB footprint text rotate | pass |
| Schematic free text translate | pass |
| Schematic free text rotate | pass |
| Schematic symbol translate | pass |
| Schematic symbol field translate | pass |
| Schematic symbol field rotate | pass |

Schematic symbol rotation is rejected by `probe`: KiCad re-lays out pin names
and numbers from the rotated pin direction, which the rigid in-memory
transform does not reproduce. The failure is explicit instead of being
reported as a clean prediction.

## Suggestion validation

`tools/suggest_validation.py` applies every returned candidate to a temporary
native file, reloads and lints it, and checks that the target finding is gone
with no new or worsened finding. Run on the two suggestion fixtures:

```powershell
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/suggest_validation.py `
    --input tests/fixtures/suggest/suggest.kicad_pcb `
    --output outputs/suggest-validation-pcb.json
python tools/suggest_validation.py `
    --input tests/fixtures/suggest/suggest.kicad_sch `
    --output outputs/suggest-validation-sch.json
```

| rule | fixture | candidates | native-validated |
| --- | --- | ---: | ---: |
| `PCB-TEXT-TEXT` | board | 3 | 3 |
| `PCB-TEXT-PAD` | board | 3 | 3 |
| `PCB-TEXT-SILK` | board | 3 | 3 |
| `SCH-TEXT-TEXT` | schematic | 9 (3 findings) | 9 |
| `SCH-TEXT-WIRE` | schematic | 3 | 3 |
| `SCH-TEXT-GRAPHIC` | schematic | 3 | 3 |
| `SCH-TEXT-PIN` | schematic | 3 | 3 |
| `SCH-TEXT-SHEET` | schematic | 3 | 3 |
| `SCH-TEXT-OUTSIDE` | schematic | 3 | 3 |

Movement cannot change `PCB-TEXT-SIZE`, `PCB-SILK-PAD`, `FP-TEXT-TEXT` or
`FP-TEXT-PAD`; those rules were removed from the suggestion set. Unsupported
rules and targets, empty searches, truncated budgets and incomplete scenes now
have distinct outcomes.

## V7 agent workflow benchmark

The three-workflow AI benchmark (native, lint/zoom/review, probe/suggest) has
not been run. It requires a stable model harness with identical instructions,
repeated trials and access to actual input/output token accounting. Reporting
estimated tool tokens as model usage would be incorrect.

Prerequisites before running V7:

1. Pin one model and reasoning configuration.
2. Use identical task prompts for all three workflows.
3. Run enough trials to separate workflow effects from model variance.
4. Record actual model tokens where the provider exposes them; otherwise keep
   estimated tool tokens separate.
5. Use the deterministic final lint/DRC as the independent correctness check.

Until then, the 30% iteration and 30% review-context targets are **not
verified**. The deterministic measurements above only establish that the new
queries are compact and fast enough for an agent loop.
