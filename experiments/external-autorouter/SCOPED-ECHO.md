# Paired Freerouting echo control

This diagnostic is for fixed-placement, add-only restoration. It is not
the production route command and does not change the default strict import.

1. Freeze the native project, selected nets, actual stored fills, routing
   rules and the exact DSN bytes. Protect every net outside the repair.
2. Run the local Freerouting binary twice in isolated run directories
   against the **same** DSN and configuration. Turn off fanout and optimizer
   in both. Turn off the autorouter for the echo; turn it on for the
   trial. Use the embedded design name as the DSN basename. Record the
   DSN and binary SHA-256, commands, exit codes, and logs. An agent must
   not provide or write the trusted echo.
3. `scoped_echo.import_scoped_echo` compares exact session geometry
   through a multiset, then feeds only the difference through the existing
   strict importer. Any missing echo record, new protected record,
   unexplained duplicate, unknown net/layer/via, or lost original
   representable copper rejects the candidate. Echo-only additions are
   not written. The input board remains authoritative. For staged repairs,
   `required_connected_nets` may include protected siblings that are already
   closed on input. It checks the full group after import but never permits
   the session to complete or change a protected net.
4. Materialize only validated target-net additions onto a separate copy
   of the original native PCB. Require byte/structure preservation of
   all original objects, independent native DRC and schematic parity,
   no remaining opens for full restoration, and visual review. The
   experimental API does not perform these acceptance steps. Do not
   transfer approval from scene geometry or the Freerouting run log.

On the frozen RP2040 Minimal reproduction, the echo contained 365 straight
wire segments and 28 vias, including normalization artifacts that were also
present in the trial. The trial added 24 target-net wire segments and no
vias, and changed none of the echo's records. The added traces restored six
missing nets, with no new native DRC findings and no parity findings.
The original 34 footprint-library warnings were unchanged. This lab case
used the same separate search-only plane guard from the previous
native-DRC-guided iteration; deriving the guard automatically is outside
this experiment.

The control records exporter behavior for a particular board and build.
It does not mean normalization is always harmless or that arbitrary
paired session files supplied by another process are trustworthy. The
experimental result depends on the frozen copper and independent native
verification.

## Staged Easyduino RP2040 west GPIO case

On the guided lower-stage snapshot, GPIO2 was already connected while GPIO3,
GPIO4 and GPIO5 were open. A new paired run explicitly protected GPIO2 and
used the same input geometry, widths, clearance and zero-via policy. Both
runs used the same new DSN with SHA-256 prefix `ee04e598bb766962`. The returned
sessions were byte-identical to those of the previously native-verified
target-all guided run. The gate accepted all four required members while
importing only seven F.Cu tracks on GPIO3/4/5, with no removals or updates
to GPIO2 or any other protected copper. The four earlier incomplete West
sessions still fail the same full-group gate. This validates a staged
handoff with existing guide geometry, not automatic discovery of the guides
or native board acceptance by the importer alone.

## Opt-in guide-seam candidate planner

This experimental post-process is separate from scoped import and does not
change routing defaults. It requires an explicit layer, vertical seam ordinate,
selected nets and a clearance floor. For each net it finds one connected
45-degree launch, upstream vertical run, short 45-degree jog and optional
collinear entrance tail into the retained guide. It rejects unsupported
or ambiguous topology and interior same-net attachments. The input determines
the anchors and guide IDs. It sweeps one common upstream x translation and
shared bend stations with lane stagger, checks complete swept copper against
fixed geometry and sibling lanes, and emits a separate candidate plus JSON
showing which UUIDs and paths changed. It uses a bounded search, not a
complete router or a proof that no feasible geometry exists.

On the native-verified Easyduino guided prefill (SHA-256 begins 58fca69e):

    python experiments/external-autorouter/guide_seam_smooth.py INPUT.kicad_pcb \
      --net /GPIO2 --net /GPIO3 --seam-y 96 --clearance .15 \
      --reserve .004 --edge-clearance .15 --refill-net GND -o CANDIDATE.kicad_pcb

The exact candidate begins 96a5ae67; the search evaluated seven stations
and chose a common +0.275 mm upstream shift. The seam and net arguments
declare the scope; the output coordinates are searched, not preassigned.
Zone outlines are reserved except for explicitly named refill nets. This
is a conservative geometric test, not a resolver for native per-net
rule overrides, a zone refill, a parity test or a production release.
Refill and compare native DRC, net connectivity, parity, plane geometry and
the exact protected native objects before accepting a candidate.
