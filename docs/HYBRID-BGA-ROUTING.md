# Hybrid agent-guided routing: iteration 11

## Scope and acceptance

This is the unchanged six-layer synthetic BGA fixture: 16 two-pair timing groups, 18 ordinary nets, 30 supply terminals and 110 required links. It is not a production design. Begin with the iteration-10 80-link native-verified checkpoint. No milestone approval is required for fixture trials; no geometry, fixed placement, ball assignments, routing-region, protected-plane or timing rules are relaxed. Every candidate is private until the filled-board audit preserves all previous terminal partitions, adds connectivity, and passes the timing audit. Native export/import is a second gate, not KiCad DRC or electrical qualification.

## Research-informed guidance

* [AMD UG583, Trace Routing](https://docs.amd.com/r/en-US/ug583-ultrascale-pcb-design/Trace-Routing): reserve high-speed paths before ordinary copper consumes them.
* [Altera PCB Traces](https://docs.altera.com/r/docs/821801/current/pcb-design-guidelines-hssi-emif-mipi-true-differential-pdn-user-guide/pcb-traces): symmetric traces and via transitions; avoid routing unrelated high-speed traces between paired vias.
* [Simultaneous Escape Routing using Network Flow Optimization](https://mnij.um.edu.my/index.php/MJCS/article/view/7006): capacity and ordered simultaneous escape, rather than treating every terminal independently.

The applicable principle is to reserve escape alternatives for **all affected terminals** before committing any trunk. The actual solver uses physical dog-bone geometries and heading-aware ordinary tree routing, not a new implementation of the papers' network-flow algorithms.

## Agent decision protocol

1. Read connectivity audit, timing reports and current geometry. Identify disconnected nets and exact pad identities.
2. Enumerate four interstitial dog-bone shifts per ball, using physical copper/drill collisions. Treat an occupied site as evidence about specific blocking units, not proof that a connection is impossible.
3. Select a bounded set of complete ordinary nets to move. Pick explicit launch offsets for the target and the victim with the fewest alternatives. Preserve differential groups as complete units.
4. Reserve the selected sites, then allocate the remaining victim endpoints jointly. Reject incomplete reservations. Route the difficult victims first, then the target and the more flexible victims. Try alternative orders only within a bounded budget.
5. Validate every branch with the strict 45-degree search and independent geometry/connectivity gate. Refill the original power outlines, preserving all previous pad partitions. Roll back even a fully routed signal candidate if a supply partition is lost.
6. Export and re-import the complete board. Verify all accepted timing groups on physical native copper. Publish only a verified improvement. Keep failed trials and exact input/output identities.

## Verified ordinary-net exchanges

Initial missing ordinary nets: SIG_12 (U1:G4 to U2:J7) and SIG_16 (U1:L4 to U3:E3). First single-target trials could route the target but strand an existing victim. A SIG_12 trial restored both victims but lost one supply connection on refill; rejected at 80 links. Joint reservation eliminated the second-order site conflict.

The plans are the zero-based `PLANS` entries in `tools/benchmark_guided_exchange.py`. Shifts below are relative to the original pad center, in mm.

| Stage | Target | Victims | Explicit shifts | Routing order | Result |
|---|---|---|---|---|---|
| 1 | SIG_16 | SIG_08, SIG_15, SIG_04 | U1:L4 (-0.4,+0.4); U3:E3 (+0.4,-0.4); U1:K4 (+0.4,-0.4); U3:D3 (+0.4,-0.4) | SIG_15, SIG_04, SIG_16, SIG_08 | 81/110 |
| 2 | SIG_12 | SIG_03, SIG_06, SIG_05 | U1:G4 (-0.4,+0.4); U2:J7 (-0.4,+0.4); U1:K3 (-0.4,-0.4); U2:J6 (-0.4,+0.4) | SIG_06, SIG_05, SIG_12, SIG_03 | 82/110 |

A separate SIG_12-first candidate also reached 81 links, but direct merging with the SIG_16-first geometry failed clearance and drill checks; it was discarded. Replaying the SIG_12 exchange against the accepted SIG_16-first board generated a new compatible route. Do not merge separately successful geometries without auditing them together.

Final ordinary-complete board: 82/110 links, 18/18 ordinary nets, 30/30 supply terminals, 9/16 timing groups (18/32 pairs), 455 tracks, 157 vias, zero internal findings and nine passing native timing audits. All 80 prior joined links preserved. It is not complete: LINK_03, LINK_05, LINK_06, LINK_07, LINK_09, LINK_10 and LINK_11 (28 conductors) remain open.

## Reproduction

Run from the repository root with the same fixture package and `PYTHONPATH=src:tools`:

```sh
python tools/benchmark_guided_exchange.py checkpoint-v10 out-sig16 --plans 3
python tools/verify_six_layer_bga.py out-sig16
python tools/benchmark_guided_exchange.py out-sig16 out-ordinary-complete --plans 1
python tools/verify_six_layer_bga.py out-ordinary-complete
```

The trials used the compiled kernel when available, a 15-second per-branch budget, original 0.10 mm ordinary width and 0.48/0.25 mm via geometry. Search exhaustion is not infeasibility. The benchmark artifacts contain the exact trial logs and native audit evidence. No claims of impedance, delay, current capacity or EMC qualification are made.

## Verified timing-group exchange: LINK_06

After the 82-link checkpoint, the agent selected a previously audited LINK_06 route from the iteration-7 balanced board. This is reuse of an existing physical route, not a new autonomous solution. Physical audit of that route against the current board identified 86 findings involving LINK_02 and SIG_02, SIG_04, SIG_08, SIG_10, SIG_14, SIG_15. The agent authorized temporary relocation of those units. Timing groups remained atomic.

The old LINK_02 layer was blocked; the deterministic partition router restored it on F.Cu. Initial restoration of all ordinary victims failed because U1:F3 had lost its legal local SIG_02 escape. The agent preserved the original two tracks `route:SIG_02:t:13`, `route:SIG_02:t:14` and via `route:SIG_02:v:2` at (11.6,28.6) mm. That physical escape was compatible with the target route. All remaining ordinary BGA endpoints were jointly allocated. The sorted restoration order connected the signals but isolated one existing supply terminal after refill; the 85-link candidate was rejected. The reverse order SIG_15, SIG_14, SIG_10, SIG_08, SIG_04, SIG_02 succeeded. For the final SIG_02 tree, the direct U1:F3--U2:E6 branch was rejected by the independent tree gate; connecting R2:2--U1:F3 instead passed.

The accepted result has 86/110 joined links, 10/16 timing groups (20/32 differential pairs), all 18 ordinary nets and 30 supply terminals, 521 tracks and 158 vias, zero internal geometry findings, and ten passing native timing audits. The complete previous 82-link partition and fixed inputs are preserved. Native export/import and audit passed. A second execution of the same exchange produced byte-identical internal board JSON (SHA-256 `57241bd46f21d79821c26ee8aa7e45cf0316b9549746bb105f102a18a7850836`). This tests reproducibility of the fixture-specific choices, not autonomous discovery by another agent.

```sh
python tools/benchmark_guided_timing_exchange.py out-ordinary-complete checkpoint-v7-balanced out-link06 LINK_06 --seconds 30 --retain-sig02-escape
python tools/verify_six_layer_bga.py out-link06
```

## Failure evidence and remaining work

The LINK_03 and LINK_05 route-catalog selections failed with the required prior timing groups. LINK_06 and LINK_07 had provisional catalog choices but initially failed ordinary restoration. Direct guided route reuse for LINK_03 and LINK_07 produced valid targets but failed to restore LINK_02; the LINK_05 replay encountered fixed/shared copper conflicts. No incomplete exchange was accepted.

On the 86-link checkpoint, uniform interstitial launch diagnostics found the following minimum-blocker candidates (this is a finite candidate model, not a global feasibility proof):

| Missing group | First minimum-blocker option |
|---|---|
| LINK_03 | LINK_02 plus seven ordinary nets |
| LINK_05 | No legal candidate in the enumerated model |
| LINK_07 | LINK_12 plus seven ordinary nets |
| LINK_09 | No legal candidate in the enumerated model |
| LINK_10 | LINK_06 and SIG_02 |
| LINK_11 | LINK_12 plus six ordinary nets |

The residual problem calls for coordinated nonuniform per-conductor escape, local rather than whole-net relocation, and paired mid-route layer transitions. These must retain the differential constraints and independently audit complete physical paths. See the research above for simultaneous escape ordering and matched transitions. The present implementation has not demonstrated those generalized capabilities. The board is not fully routed, nor qualified by native KiCad DRC, SI/EMC or PDN analysis.

A final guided LINK_10 trial selected the two-blocker launch option (LINK_06 and SIG_02) and used the existing congestion recovery command with a 20-second group budget. The target search exhausted that budget before a route was found; the 86-link checkpoint was preserved.
