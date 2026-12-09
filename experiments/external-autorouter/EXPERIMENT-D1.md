# Experiment D: catalog-informed, scoped BGA decoupling rework

Open `D-decoupling-clean/stm32h750-dev.kicad_pro` in KiCad 10.0.8. The board is a successful bounded experimental candidate, NOT a fabrication release. The `*-INCOMPLETE.kicad_pcb` files in evidence are intermediate snapshots, not final boards. No restricted ST source or derived ST geometry is distributed.

## Scope and acceptance

Baseline: C final PCB SHA-256 `9eb9be4f3d3350fbbec298d028abb2e126677f2ac9fac4804a7c917803575d03`. D final `c06f7fb9242faac72fe7da67dda119887fa5b84841c6086d41a960e0584fed28`. C SDRAM placement and routing remain exactly unchanged. Select two 100 nF 0603 capacitors, C9 and C24, whose old +3V3 via-in-pad and GND leaf segment can be removed without touching other native objects. Preserve all other copper and original project rules. Agent selected the scope and heuristic, not the catalog. The actual pinned Antmicro reference pattern validates 265 BGA ball positions and 27 +3V3 associations; only the compatible decoupling pattern is used. The earlier MB1381B SDRAM work is background evidence, not an input to this rework. Public catalog regeneration remains pending; known series-termination data is not used.

Grid search: 0.25 mm, cardinal rotations, target pad and courtyard shapes, 0.102 mm minimum geometric clearance, BGA courtyard projection; score is sum of nearest same-net ball distances plus 0.35 times reference hint cost. C9 38 feasible candidates, C24 36 after fixing C9. Sequential distance-only control uses the same first choice, then selects C24 differently. Proxy sum C 28.642241 mm, D 4.184392 mm, distance-only control 4.166821 mm; 85.39% reduction relative to C, no demonstrated independent improvement from the catalog prior. C9 goes (138,79.5) to (151,92) at 270 deg; C24 (150,106) to (146.25,101) at 180 deg. Both remain B.Cu. C9 has explicit F17/G16 escape-via connections. C24 power attaches to U12 escape track, ground joins C23 shared ground branch. These are geometry observations, not PI qualification. D avoids the two original via-in-pad connections; no new vias.

Seed native DRC 0 violations, 4 opens, 0 parity. Reused C's benchmark, NC adapter and protected DSN/SES exchange. Four degenerate exported wires (quantized coincident endpoints) removed from DSN only; native source objects remain exact. 2,089 tracks and 490 vias verified in both directions at 1.1 um exchange tolerance. Freerouting 2.6.0 AppImage official SHA-256 `8f055118db48f7332b13126fbc30ac868aeee464804a6b51ad2e7281064ea7c0`. Same 0.102 mm nominal width, F.Cu/In3.Cu/B.Cu route layers, through via dimensions 0.4064/0.2032 mm; optimizer off to preserve unrelated geometry. Raw SES includes 28 segments, no vias, and omits fixed input objects; raw import has 461 opens and 3 violations. Unscoped merge correctly rejected overlap on unrelated nets; scope filter retains only the four B.Cu same-net endpoint-connected components attached to the moved pads (8 segments) and discards 20 unrelated repair segments. Exact fixed-input restore followed by native refill/DRC: 0 violations, 0 opens, 0 parity. Independent second refill/recheck passes with byte-identical final PCB. All 2,579 retained native objects match exactly, 67 original protected objects included. Exactly 2 tracks and 2 vias removed, 8 tracks added. 122 other footprints fixed, all 708 physical pad identities, nets and layers retained; max pose transform residual zero at reported precision. 59 project/library files byte-identical; 136 non-GND/non-+3V3 net lengths unchanged. No new via geometry or routing layers.

| Metric | C | D |
|---|---:|---:|
| Vias | 492 | 490 |
| Segments | 2,091 | 2,097 |
| Planar length mm | 4,437.166 | 4,440.281 |
| Native opens / violations / parity | 0/0/0 | 0/0/0 |
| Two-cap nearest-ball distance sum mm | 28.642 | 4.184 |

The placement plan repeated byte-for-byte; a second routing run on the exact DSN reproduced all 8 scoped segment geometries (ignore generated UUIDs/job metadata). 11 focused regression tests passed (6 existing exchange tests + 5 catalog tests with actual package). Five inherited ignored native checks remain. No impedance, loop inductance, return-plane continuity, SI/PI, EMC, thermal, manufacturing or mechanical qualification; C24 ground return is shared. D is not a general placer or router and does not establish superiority of reference-informed vs distance-only placement. Full CI and public catalog regeneration remain outstanding. Do not launch further indiscriminate metric optimization.

## Reproduce / inspect

Dependencies: supplied local C archive, core `kicad-scene` checkout (the supplied older core source was used), `kicad-scene-reference` importer/catalog code at `f5f8ec7`, Python with Shapely, NumPy, Matplotlib, Brotli, and native KiCad 10.0.8 and Freerouting 2.6.0. AppImage can be extracted with `--appimage-extract`; use `AppDir/sharun python3.11` for PCB native Python, `AppDir/AppRun kicad-cli` for native CLI, and Freerouting `AppRun` with `xvfb-run -a`. No network calls needed. The existing A/B/C scripts are reused unmodified except new bounded orchestration helpers.

1. `scripts/catalog_probe.py` with the local catalog, `evidence/placement/C-final-geometry.json`, `C-poses.json`, `--board antmicro-stm32h7-renode-reference-platform --pattern antmicro-stm32h7-renode-reference-platform:bga_backside_decoupling:u1-3v3-gnd --anchor U1 --package-id 23b543153342a1899daababeb8791ca9e383296ad88991ecef4c2d99986260fd --net +3V3=+3V3 --net GND=GND --output probe.json`. This yields same hints as the original C seed probe.
2. `python scripts/plan_d.py evidence/placement/C-final-geometry.json evidence/placement/C-poses.json evidence/placement/catalog-probe.json evidence/placement/original-protected.json plan.json`. `python scripts/create_seed.py "$C_BOARD" plan.json seed moves.json`; native Python `scripts/native_pose.py write seed/stm32h750-dev.kicad_pcb moves.json seed/stm32h750-dev.kicad_pcb`; refill with native CLI `pcb drc --format json --severity-all --refill-zones --save-board --schematic-parity -o seed-drc.json seed/stm32h750-dev.kicad_pcb`.
3. Reuse `benchmark.py --native-python "$NATIVE" prepare seed/stm32h750-dev.kicad_pcb prepared --width .102`; `strip_nc_dsn.py prepared/input.dsn prepared/nc.dsn nc-ledger.json`. Copy prepared/exchange to exchange-seed; replace its PCB with seed board; apply `benchmark.exchange_board` to remove nonrestrictive BGA_ESCAPE rule area from exchange only. Native Python `benchmark.py _native export exchange-seed/stm32h750-dev.kicad_pcb seed.dsn`; `normalize_fixed_dsn.py seed.dsn seed-normalized.dsn quantization.json`; `protected_exchange.py prepare prepared/nc.dsn seed-normalized.dsn seed/stm32h750-dev.kicad_pcb prepared/input.dsn fixed-ledger.json`. Update `prepared/prepare.json` dsn_sha256 with hash of final input DSN. Actual command options recorded in `evidence/router/command.json`; substitute local binary and file paths. `benchmark.py run` performs raw SES import and DRC; exit 2 is expected at raw gate because fixed objects are missing.
4. Scope raw imported board: `scope_session.py RAW_PCB SEED_PCB plan.json scoped.kicad_pcb session-scope.json`. Copy raw project directory to merged/native; `protected_exchange.py merge SEED_PCB scoped.kicad_pcb merged/native/stm32h750-dev.kicad_pcb merge-ledger.json`. Run native DRC/refill as above. Use native pose read and extract_review_geometry, then `audit_placement.py` and `verify_d.py C_BOARD FINAL_BOARD SEED_PCB plan.json evidence/placement/original-protected.json FINAL_DRC verification.json`. Use the original C project directory for all immutable project/library comparisons. All script paths in recorded commands are original environment paths; adapt to local installation.
5. `evidence/router/input.dsn` and `output.ses` are exact exchange files, repeat run under `evidence/repeat-router/`. The native project includes inherited DRC ignores; review actual KiCad project and rule settings. Use SHA256SUMS for file integrity.


## Repository checkpoint

This report reproduces the local experiment record. The original bundle retains the complete native design and evidence; the repository stores only the reproducible source scripts, this report, and checksums. The scripts are under `decoupling/d1/`; unchanged helper files are symlinked to their existing implementations. Reproduce using the original archive layout and adjust the local installation paths as recorded below.

Archive: `stm32h750-catalog-informed-experiment-d.zip`

SHA-256: `5099081b305960efcf63be7b62de0392ee1a61dc967e57a6b205f29072122818`

Final board SHA-256:

- `D-decoupling-clean/stm32h750-dev.kicad_pcb`: `c06f7fb9242faac72fe7da67dda119887fa5b84841c6086d41a960e0584fed28`

The original report refers to the pre-commit state; this checkpoint now records its code and documentation on the experimental branch.
