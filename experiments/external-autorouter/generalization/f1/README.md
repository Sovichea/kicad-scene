# F1: transfer of protected external routing to compact radio (rejected)

**Checkpoint status: FAIL, incomplete routed candidates. Do not fabricate either candidate.** The original source-generated radio is the baseline, not a new fabrication-qualified design. E1–E3 electrical screening is frozen. No electrical solver or component-level SI/PI optimization is part of this trial.

## Scope and provenance

Agent selected the existing compact-radio demo (EFR32FG25, four layers, 56 footprints, 54 front/2 back; four locked connectors) rather than another STM32H750 iteration. Preserve assembly sides and all footprint poses. The actual source data contains 416 tracks, 104 vias, eight zone outlines, rather than the older demo README's counts. Use the supplied `kicad-scene-main(2).zip` SHA-256 `0d74df93fbf1a2358b2c0d7db489a1c3b76402fd65e66ef88883fe4f1ffc60b9`. The source placement, copper, board settings, project rules and routing policy Git blob identities match the branch at `bc8dcb3a6bca5c9829edff29b494d60b0469e00f`; generator scripts and design fingerprints differ from that branch. Do not imply that the current HEAD was built. The supplied snapshot is the reproduction input; the complete generated baseline project is included in the local bundle. Existing manufacturer-reference-based placement is retained; F1 does not test new placement or independently demonstrate catalog benefit. The local pre-r2 catalog had no matching EFR32/FG25/BRD4270/Silicon Labs token in its 86 board summaries. No incompatible catalog hint was forced; regenerated remote catalog was not retrieved. No ST restricted data is used.

Build from source with `PYTHONPATH=<snapshot>/src python <snapshot>/demo/compact-radio/source/generate-project.py build`. The generator produced all seven schematic sheets, matching source layout geometry, zero independent ERC/parity findings and completed scene fill/verification. The initial build command was terminated by the runner timeout after these results, rather than observing its final exit status; the resulting project was checked independently with native KiCad 10.0.8. Baseline native board SHA-256 `53c1988cdd40a8eba08c7fe39d97a9a6407853a5a364b5a9bc7f402c0c507c71`; 0 opens, 0 schematic parity issues, 3 via-dangling warnings (two SPI_MISO, one J4-Pin_6). Five inherited ignored DRC checks. Nominal 0.15 mm GPIO track width, 0.50/0.20 mm through vias, 0.65 mm minimum via-center separation (source routing policy), preserve In1.Cu as a dedicated GND plane; prefer F/B only, In2.Cu fallback allowed as exploratory. Source In2 weight 3 was not translated into the router settings; fallback is not a policy-equivalent exchange. All non-GPIO copper and eight zone outlines fixed, including RF, clock, reset, SPI, power and ground. Existing original In2 signal tracks retained.

## Method and gates

Remove exactly all 19 routed ordinary header GPIO nets (181 segments, 27 vias). Seed: 235 tracks + 77 vias protected, 19 native opens exclusively on these GPIO nets, zero parity, two inherited SPI via warnings. Existing `benchmark.py`, singleton NC adapter and protected exchange reused. Parameterize the previously hard-coded via padstack mapping (existing STM32 default preserved). Radio mapping explicitly matches the actual conventional through-via DSN padstack. Both coverage directions pass 1.1 um tolerance; 18 singleton NC assignments omitted only in exchange. Native source pads/netlist/placements/zone outlines and rules unchanged. Scope SES output to the 19 nets, discard other additions, restore all native fixed geometry exactly. Reuse original project files rather than SES-import-rewritten project defaults. Refill in native KiCad and independently audit new widths, via dimensions and spacing, protected identity and connectivity. Baseline warning UUIDs allow only inherited warnings for this screening gate. No waiver of new errors or opens.

Freerouting 2.6.0 supplied AppImage SHA-256 `8f055118db48f7332b13126fbc30ac868aeee464804a6b51ad2e7281064ea7c0`; both arms 80 s bounded router timeout, optimizer disabled, 150 um neck width, no automatic neckdown. Commands are recorded in the archive. Outer layers only, then In2 fallback on same exact input. Neither passed. Router timed out in both arms; not proof these constraints are globally infeasible. Raw router scores are not authoritative after native refill.

| Metric | Baseline | Outer | In2 fallback |
|---|---:|---:|---:|
| Track segments | 416 | 424 | 369 |
| Through vias | 104 | 95 | 93 |
| Planar track length (mm) | 747.530 | 729.600 | 725.567 |
| Router-reported GPIO opens | N/A | 3 | 1 |
| Native GPIO opens | 0 | 3 | 1 |
| Native +3V3 opens | 0 | 11 | 4 |
| Native total opens | 0 | 14 | 5 |
| Native warnings (inherited only) | 3 | 2 | 2 |
| Native parity issues | 0 | 0 | 0 |
| Via pairs below 0.65 mm | 0 | 5 | 3 |
| Fixed native objects retained | N/A | 312 | 312 |
| Immutable source files preserved | N/A | 31 | 31 |
| Unrelated +3V3 SES objects discarded | N/A | 38 | 8 |
| Acceptance | baseline | FAIL | FAIL |

Important finding: preserving explicit copper and zone outlines does NOT preserve the electrical connectivity of derived copper fills. New GPIO routing fragments +3V3 pours. The lower length/via metrics are not a valid improvement because neither candidate is complete. Source via spacing rule was not encoded as a hard exchange constraint; independent post-check detects the failures. In2 fallback allowed 54 total In2 segments including 8 retained. No new In1 routing. Repeated seed plan byte-identical. Refilled candidate boards byte-identical on native rerun, identical open counts by net and warning counts, though the native report chooses different representative copper endpoints for some +3V3 opens. Router runs not repeated; do not claim routing determinism. 8/8 focused existing and added regression tests passed. Full CI not run.

## Decision and next bounded checkpoint

F1 is a rejected generalization attempt, not a delivered design. Leave D3 and original radio untouched. The next scope should be protected zone connectivity and explicit via spacing in the DSN exchange, not numerical electrical optimization: treat the necessary power-copper corridors/fills as engineering constraints, preserve the existing radio routing outside a bounded GPIO group, review the actual native fill and independent topology, and test at most one revised exchange plus verification before deciding whether this workflow generalizes. Do not automatically route around or waive these hard failures. Any RF/SI/PI qualification is a later post-layout activity. Full local PCB evidence stays outside Git; only source/scripts/reports and compact results are committed.

## Reproduction

Use the supplied snapshot, the same KiCad/Freerouting versions, and Python dependencies. `run_f1.sh` records the pipeline for a fresh run from an existing baseline native project. Set `W`, `N`, `R`, `CORE`, `BASELINE`, `S` as documented in the script. The full archive contains the input baseline, both **INCOMPLETE** candidates, raw and fixed DSN/SES exchanges, native reports, router logs, scripts and checksums. The repository sources reference existing helpers by symlink. The archive includes their resolved copies for standalone reproduction. Source generation and native verification are separate from electrical simulation.
