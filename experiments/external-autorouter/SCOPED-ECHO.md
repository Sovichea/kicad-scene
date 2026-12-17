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
   not written. The input board remains authoritative.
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
