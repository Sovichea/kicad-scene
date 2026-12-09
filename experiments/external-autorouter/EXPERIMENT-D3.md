# Experiment D3: double-sided assembly, paired catalog and geometry-only control

Open `D3-reference-clean/stm32h750-dev.kicad_pro` in KiCad 10.0.8. The independent control is `D3-distance-control-clean/stm32h750-dev.kicad_pro`. Both are routed experimental candidates, not fabrication releases. Intermediate boards marked INCOMPLETE must not be used as final designs.

## Scope and decisions

The user explicitly permits double-sided assembly. D1 is the fixed baseline, SHA-256 `c06f7fb9242faac72fe7da67dda119887fa5b84841c6086d41a960e0584fed28`. Its 87 front and 37 back footprints remain on their original sides. Agent selected C19, C16 and C25, the three most distant eligible MCU 100 nF 0603 +3V3/GND capacitors with isolated power via-in-pad and removable GND leaf track (exclude C56, not in MCU group). No other footprints or net assignments changed. Reused D1's 0.25 mm grid, cardinal rotations, BGA projection, fixed copper clearance and courtyard search, with independent sequential arms (same reference order C19,C16,C25; reference weight .35 versus zero). The source reference is the validated 265-ball STM32H753 Antmicro Renode BGA pattern, pinned package `23b543153342a1899daababeb8791ca9e383296ad88991ecef4c2d99986260fd`. 24 backside hints are allowed; source 0402 geometry is not copied to the target 0603 packages. No series-termination pattern or restricted ST data is used.

Initial native seeds exposed two dangling GND tails from old C19 and C25 branches. Verified tails terminate respectively at retained GND via and retained C23 pad/junction; no original protected ID removed. The corrected `plan.json` records the two explicit additional removal IDs. Both corrected seeds have zero native violations, six expected opens, zero parity issues. All 121 other footprint objects and 708 pad identities, nets and layers preserved. Original 67 protected objects retained. Six initially selected copper objects plus two dangling tails removed (5 segments, 3 vias).

Reused existing protected DSN/SES exchange and NC adapter, KiCad 10.0.8 and official Freerouting 2.6.0 AppImage SHA-256 `8f055118db48f7332b13126fbc30ac868aeee464804a6b51ad2e7281064ea7c0`. Nominal 0.102 mm routing width, layers F.Cu/In3.Cu/B.Cu, via 0.4064/0.2032 mm, optimizer disabled. Each raw session has 33 segments, no new via. Scope filter preserves the 13 B.Cu +3V3/GND endpoint-connected segments and discards 20 unrelated repair segments. Fixed exchange audit in both directions and exact native merge passed. Both arms: zero opens, zero DRC violations, zero parity; second refill/recheck byte-identical. 2,579 retained copper objects exactly match D1 (2,092 segments + 487 vias), all 67 original protected objects, 59 immutable project/library files and 136 other net lengths. Reference repeat initial plan byte-identical and exact input DSN rerun reproduced all scoped track/via geometry ignoring UUIDs. 11 focused exchange/catalog regression tests passed.

## Results

| Metric | C | D1 | D3 reference | D3 distance |
|---|---:|---:|---:|---:|
| Three new caps distance proxy mm | 35.440 | 35.440 | 9.908 | 9.908 |
| All five moved caps distance proxy mm | 64.082 | 39.624 | 14.092 | 14.092 |
| Tracks | 2091 | 2097 | 2105 | 2105 |
| Vias | 492 | 490 | 487 | 487 |
| Planar track length mm | 4437.166 | 4440.281 | 4441.341 | 4441.341 |
| Native opens / violations / parity | 0/0/0 | 0/0/0 | 0/0/0 | 0/0/0 |

Both independent searches choose identical physical pad geometry, with the references C16 and C25 exchanged. All routed track and via geometries are identical between arms ignoring UUIDs. The catalog prior provides no independent improvement for this bounded group. Three new capacitor connections each reach actual U1 power/ground balls through existing escape vias: reference arm C16 C17/C13; C19 E11/C13; C25 L5/N1. C16 and C19 share the C13 ground via. The geometry is not an electrical loop inductance measurement, and shared return paths must be evaluated against transient current requirements. No SI/PI, impedance, plane continuity, EMC, thermal, assembly or fabrication qualification. Five inherited DRC ignores remain; full CI and regenerated public catalog remain outstanding. Stop this placement prior PoC here: feasible, no measured added value versus geometry-only control. Further work should use electrical objectives, not arbitrary placement metric iterations.

## Reproduction

Use the local D1 archive, supplied catalog, core checkout and reference checkout (same verified source modules as D1), Python with Shapely, NumPy, Brotli, and native KiCad and Freerouting AppImages. No network required. `scripts/run_arm.sh` records the actual pipeline and installation paths; adapt paths to your local installation, create empty `reference` and `distance` run directories, and copy the respective final `evidence/<arm>/plan.json` there. The initial search can be reproduced with `plan_d3.py D-final-geometry.json D-final-poses.json catalog-probe.json original-protected.json initial-plan.json reference` (or `distance`). For the corrected seed use recorded `plan.json`, which adds the two explicitly reviewed tails. Use `catalog_probe.py` with the same flags recorded in the D1 README, substituting D1 geometry and poses. Reuse `run_arm.sh reference` and `run_arm.sh distance` to regenerate seed, export, scoped merge, native validation and recheck. Repeat `benchmark.py run` with reference prepared directory and exact same router settings; scope the repeat output and run `compare_d3.py RUN_DIR BASELINE_EVIDENCE_DIR`. The bundle's baseline directory contains the original geometry/pose data needed by these scripts. Run the existing focused tests with REFERENCE_CATALOG and EXPERIMENT_C pointing to the local supplied inputs. `SHA256SUMS` covers the distributed files; no restricted ST geometry is included. No remote repository changes were made.


## Repository checkpoint

This report reproduces the local experiment record. The original bundle retains the complete native design and evidence; the repository stores only the reproducible source scripts, this report, and checksums. The scripts are under `decoupling/d3/`; unchanged helper files are symlinked to their existing implementations. Reproduce using the original archive layout and adjust the local installation paths as recorded below.

Archive: `stm32h750-double-sided-experiment-d3.zip`

SHA-256: `993be303c202db574eacb6f072d65955f4043b2987bd34abd4561ebdbf100c96`

Final board SHA-256:

- `D3-distance-control-clean/stm32h750-dev.kicad_pcb`: `22bb37ae260c9fd7997ce40a5955714861d93160c2f3f5bb122afd9069e812a8`
- `D3-reference-clean/stm32h750-dev.kicad_pcb`: `9ca4fd47d13679ecd03fe2909fb4e80b71221467d0e3596e2c93975cda542779`

The original report refers to the pre-commit state; this checkpoint now records its code and documentation on the experimental branch.
