# Experiment D2 local: front-side decoupling trial, not single-sided assembly

Open `D2-front-decoupling-clean/stm32h750-dev.kicad_pro` with KiCad 10.0.8. This is a routed local side-placement comparison, **not a single-sided assembly design**, not fabrication-qualified.

## Assembly feasibility and policy

C and D1 both have 87 front and 37 back footprints. D2-local has 89 front and 35 back. The hard front-only policy rejects all three. DS1, the LCD connection footprint, intersects SW1, R31 and C59 courtyards when flipped natively at its existing anchor. A full front-only placement needs an explicit mechanical redesign decision for DS1 and relocation of all remaining backside footprints, with rerouting. No automatic exception is inferred.

Matched Antmicro BGA catalog pattern contains 24 back-side hints and three front-side hints, all front-side 4.7 uF. None matches the same-side 100 nF case, so the reference prior is excluded. The local trial uses target geometry only. The policy gate has five passing synthetic regression tests and was evaluated against actual C/D1/D2 pose maps.

## Measured local comparison

| Metric | C | D1 | D2-local |
|---|---:|---:|---:|
| Nearest MCU power/ground pad distance sum (mm) | 28.642 | 4.184 | 11.163 |
| Track segments | 2091 | 2097 | 2096 |
| Through vias | 492 | 490 | 492 |
| Straight track length (mm) | 4437.166 | 4440.281 | 4442.023 |
| Native opens/violations/parity | 0/0/0 | 0/0/0 | 0/0/0 |

C9 and C24 moved to F.Cu; C9 (154,99.75) angle 270 degrees, C24 (140.25,85) angle 180 degrees. All other 122 footprints fixed. Same bounded leaf-removal ledger as D1; removed two segments and two vias, added seven segments and two conventional through vias. Raw SES contains 27 segments and two vias; retain only selected endpoint-connected objects. 2579 remaining native objects (including 67 original protected), 59 project/library files, 708 physical pad identities/nets, and all 136 other net lengths preserved. Native seed had four opens and zero findings/parity. Fixed wiring coverage passed both directions at 1.1 um. Final refill/recheck passed byte-identically, PCB SHA-256 `fe089fabb60921c7c4a531355bee1a7498a40d6a2f6889c79dd81ffc9ec5a274`. Placement plan repeated byte-identically. Router repeat not executed. Five inherited native DRC ignores remain. No electrical/PI/SI/EMC/mechanical/manufacturing qualification. Nearest-ball distance is a proxy, not loop inductance.

## Reproduce

Use archived C native board and original supplied KiCad/Freerouting binaries. Existing benchmark/exchange scripts are reused from D1. Set PYTHONPATH to core `kicad-scene/src` and `scripts`. All original container paths in evidence are illustrative; substitute local paths.

1. `flip_native.py C_BOARD evidence/flip-template.json TEMPLATE_BOARD` (native KiCad Python), then `native_pose.py read TEMPLATE_BOARD flipped-poses.json` (native) and `extract_review_geometry.py TEMPLATE_BOARD flipped-geometry.json` (ordinary Python).
2. `same_side_plan.py evidence/C-final-geometry.json evidence/C-poses.json flipped-poses.json flipped-geometry.json evidence/catalog-probe-final-C.json evidence/D1-plan.json plan.json`. Use `create_seed.py C_BOARD plan.json SEED_DIR moves-legacy.json`; native `flip_native.py SEED_BOARD evidence/moves.json SEED_BOARD`; native DRC with refill/save/schematic parity.
3. Use same fixed exchange preparation workflow as Experiment D1 README; `benchmark.py prepare`, singleton NC filter, seed DSN export, `normalize_fixed_dsn.py`, `protected_exchange.py prepare`; replace prepared input hash. Use actual recorded router options with local paths.
4. `scope_front_session.py RAW_IMPORTED_BOARD plan.json scoped.kicad_pcb scope-ledger.json`; `protected_exchange.py merge SEED_BOARD scoped.kicad_pcb FINAL_BOARD merge-ledger.json`. Independently refill/check native DRC. `assembly_policy.py evidence/C-poses.json evidence/final-poses.json POLICY.json` must exit nonzero with front-only policy `{"mode":"single-sided","side":"F.Cu"}`. Inspect evidence/assembly-audit.json for detailed counts. Do not promote as a single-sided assembly candidate.


## Repository checkpoint

This report reproduces the local experiment record. The original bundle retains the complete native design and evidence; the repository stores only the reproducible source scripts, this report, and checksums. The scripts are under `decoupling/d2-local/`; unchanged helper files are symlinked to their existing implementations. Reproduce using the original archive layout and adjust the local installation paths as recorded below.

Archive: `stm32h750-experiment-d2-local.zip`

SHA-256: `47323e8c6e40b380e1586b091587b6c14311bab2b1ad729905d9123a7025abf4`

Final board SHA-256:

- `D2-front-decoupling-clean/stm32h750-dev.kicad_pcb`: `fe089fabb60921c7c4a531355bee1a7498a40d6a2f6889c79dd81ffc9ec5a274`

The original report refers to the pre-commit state; this checkpoint now records its code and documentation on the experimental branch.
