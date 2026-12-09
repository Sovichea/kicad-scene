# Experiment A: six-layer STM32H750 baseline

Freerouting 2.6.0, same 124-component D1 placement, six layers, three
signal layers, original native rules and schematic. No microvias.
The raw DSN trial reached zero internal opens and violations in 646.02 s,
then spent over 11 min in optimization without exporting a session. It was
deliberately interrupted after about 23 min of its 30 min cap; no native
raw result is claimed. The adapter trial omitted 83 explicit singleton NC
assignments without removing pads (BGA proposals 265 -> 191, committed
250 -> 184). It disabled automatic neck-down and requested 102 um neck width.
Routing completed internally in 330.05 s; the 10 min cap interrupted the
optimizer after a non-improving pass and exported the incumbent.
Runs partially overlapped, so times are not controlled performance evidence.

Native KiCad 10.0.8 results:
| Metric | D1 | Adapter SES | Native cleanup |
| --- | ---: | ---: | ---: |
| Opens | 0 | 0 | 0 |
| Other findings | 0 | 55 dangling tracks | 0 |
| Parity | 0 | 0 | 0 |
| Vias | 740 | 512 | 509 |
| Segments | 5328 | 2422 | 2360 |
| Planar length mm | 4735.939 | 4837.310 | 4728.294 |

Blanket deletion of dangling tracks is unsafe (opens increased by 21 in
the adapter candidate; rollback). Some flagged tracks extend past an actual
junction, so the accepted cleanup trimmed existing centerlines to same-net
anchors and removed redundant stubs/vias. Four native-verified transactions:
55 -> 28 -> 3 -> 2 -> 0 findings; zero opens and parity throughout,
no change to nonrouting objects, project or schematic. No new routes.
Final independent refill/recheck produced the same board hash. All tracks
0.102 mm, conventional 0.4064/0.2032 mm through vias, three intended signal
layers. Five inherited ignored checks remain.

95 matched closed two-pad nets: D1 vs cleaned Freerouting:
planar length 3032.732 vs 2795.730 mm; vias 354 vs 208; segments 3369 vs
1330; degree-two bends 2783 vs 1009; median copper stretch 1.270 vs 1.173.
Bend counts are geometric proxies, not timing measures. Whole-board planar
length effectively unchanged. Actual plots show more regular BGA dogbones
and coherent inner-layer routing but long routes and placement deficiencies
remain. This is not a professional layout signoff or fabrication approval.

Deliverable stm32h750-freerouting-experiment-a.zip contains both native
candidates, exact SES, command and router logs, input DSN, adapter ledger,
native reports, cleanup transaction logs, reproduction scripts, same-scale
plots, and checksum manifest. Interactive review exported separately.
No vendor binaries or design archives committed. Production engine and main
unchanged. Stop A; the separate engineering-guided and reference-informed
placement experiments remain open. No new general-purpose router required
to reproduce this successful connectivity result.
