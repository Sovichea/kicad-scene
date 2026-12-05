# Compact radio critical routing

**M4 · IN_PROGRESS**

The approved [M3 placement](M3-PLACEMENT.md) is the native board with
SHA-256 `cdcc005eb3c60998c91197b725c9252caf6fdb639e5cae93c21e1e2003c5e53d`.
The routing baseline retained all 214 pad shapes, 29 holes and pad nets
from that board. Its maximum pad-edge readback difference was below
0.000001 mm. The board remains centred inside the KiCad worksheet.

The initial audit and layer review reported zero connected links and 149
expected open links. It listed four projected overlaps between front-side
parts and back-side headers as fixed overlaps:

- C6, C7 and C20 against J3.
- R4 against J4.

KiCad 10.0.8 reported zero native placement violations on the approved
board. The original routing audit compared courtyard polygons across both
sides, and the checkpoint rejected any fixed overlap, including the four pairs
above. The first checkpoint covered U1.21 to LN1.1 and U1.20 to LP1.1.
It proposed two 1.504 mm traces at 0.12 mm width, with zero skew and no
vias, and found no non-open electrical DRC findings. The checkpoint
rejected the transaction and emitted no routed board.

The local evidence is in `outputs/compact-m4`:

- `baseline-verified-audit.json` and its layer review SVG.
- `001-launch-intent.json` and `001-launch-report.json`.

The corrected audit reports zero findings and accepts the same TX launch
checkpoint. Review of the copper at the pad row showed symmetric fanout.
The GND ratsnest crossing near C5 and U1.19 is reserved for local plane
attachment. The native checkpoint has zero DRC violations, zero schematic
parity issues and 147 unrouted links. In1.Cu reference coverage remains
pending plane fill.

- `side-aware-audit.json` records the corrected baseline.
- `002-launch.json`, `002-launch-report.json` and the review SVG record
  the accepted checkpoint.
- `002-native/radio.kicad_pcb` is the native checkpoint board with
  SHA-256 `8ba24f4171f96d435b53d27c5a369555ab2909de7274a4299e8a45e1e983d0a8`.

Two more atomic checkpoints passed. The layer renders show straight,
equal-length F.Cu traces with no vias at each checkpoint.

- `004-ladder.json` connects LN1.2 to LN2.1 and LP1.2 to LP2.1.
  Both traces are 0.810 mm long. The preceding combined attempt
  (`003-ladder-report.json`) rejected the auxiliary capacitor attachments.
  Those attachments remain open.
- `005-balun.json` connects CN4.2 to U4.3 and CP4.2 to U4.4.
  Both traces are 1.580 mm long. Earlier RF copper was protected.

The complete RF signal path is routed in `019-cm1.json`. Checkpoints
006 through 013 close the matching capacitors and their branches, 014
through 017 close the receive and antenna paths, and 018 through 019
close the unbalanced balun branch. The RF signal traces are on F.Cu
and use no signal vias.

The independently audited `020-returns.json` adds five ground vias
for the matching shunts, the balun and the MCU RF ground pins. The
balun ground pins share one local via after the audit rejected the
spacing between two separate holes. The native RF review board
`outputs/compact-m4/rf-review/radio.kicad_pcb` includes the filled
In1.Cu ground plane. Its SHA-256 is
`933ed3292b3bd8f64a5034095fa26fc5f8a100a7edc55bb485fbb22effa449ce`.

Native KiCad reported zero DRC violations, zero schematic parity
issues and 116 remaining open links, with no open RF signal links.
The signal centreline has ground coverage apart from the last
1.1205 mm within the SMA signal pad antipad. Every RF return via
touches the ground fill. Clock and power routing remain open at M4.

Checkpoint `021-dedicated-returns.json` supersedes the shared balun via.
U4.2 and U4.5 each use a dedicated 0.50 mm via with a 0.20 mm drill.
The via centres are 0.71 mm apart. Native readback confirmed all six RF
return vias and all four plated SMA ground pins connect to the refilled
In1.Cu plane. The RF signal geometry matched the prior checkpoint.
KiCad reported zero DRC violations and zero schematic parity issues.
The review board is `outputs/compact-m4/rf-dedicated-gnd/radio.kicad_pcb`,
SHA-256 `271f5f7229156b0a1f2b68200f87f717f017de6aad8727c6817a18be1a77cd0a`.

## Routing order correction

At the maintainer's direction, routing resumed from 021 with the paired
RF launch already protected. Checkpoints 040 through 045 routed both
oscillators and both tuning-capacitor attachments on F.Cu at 0.20 mm.
Checkpoint 054 added four dedicated oscillator ground vias. SCLK stays
on F.Cu. MOSI, MISO and chip select use the outer layers. The first MOSI
detour crossed beneath X2 and was replaced with a route around the
oscillator. Continue reviewing the SPI reference and return at its layer
transitions as the power planes and local bypasses are completed.

The previously checked USB and LDO branches were replayed after the
clock and SPI checks. Geometry audit found no new conflicts. The
native board at `outputs/compact-m4/ordered-power/radio.kicad_pcb`
has both inner planes filled, 82 open links, zero native DRC violations
and zero native schematic parity issues. SHA-256
`256324cb6a929ac9c288d6448a2c5a3250f8efdde89b77aa6903203fe57f299c`.
Use `056-spi-pullup.json` as the routing parent. The remaining MCU
power and ground paths are still in progress.

## Full-board routing work

The latest native candidate is
`outputs/compact-m4/full-routing-work/radio.kicad_pcb`, from routing
parent `097-pd07.json`. It includes the RF, oscillator, SPI, regulator,
MCU supply and return paths, plus the reset, debug and some header
connections. Both inner planes are filled. Native KiCad found zero DRC
violations and zero schematic parity issues with nine GPIO connections
open. The board SHA-256 is
`d70a10b7e845080c63a1c10d93ceeef150eec085317590b519455a45d5a7a3b9`.

The missing connections are J3 pins 2, 4, 5 and 6, and J4 pins 4, 5,
9, 10 and 11. Bounded searches at 0.20 mm failed at several MCU escapes.
Reversing the PB03/PB02 order exchanged which branch cleared the row.
The retained candidate keeps PB02 and all subsequent checked routes.
The remaining work requires removing and replanning the conflicting
GPIO escapes as local groups while preserving RF, clock, SPI and power.

## Wider mechanical candidate

The proposed outline is 26.48 × 53.00 mm, from (135.26, 78.50)
to (161.74, 131.50) in the KiCad worksheet. It adds one 2.54 mm grid
interval on each side while preserving connector poses, header pitch
and row spacing, and the USB mating datum. The added strips create
room to relocate passives and free space near the MCU for via drops.
The nine GPIO opens remain for that fanout revision.

The board is `outputs/compact-m4/wider-proposal/radio.kicad_pcb`,
SHA-256 `404eaaf33394d4bddc8e7f5a0e1cafb32911a31e4ad579a9554b1f08915cb7f3`.
Native KiCad reported zero DRC violations and schematic parity issues
after refilling both planes. The maintainer approved work on this
outline with “go ahead”.

On the wider board, C10 and C11 moved 2.54 mm outward and their
plane attachments moved with them. IOVDD1 was rerouted to C10.
The revised escape allowed PA08 (U1.37 to J4.10) to close. The
two SWD routes that conflicted with this change were rerouted.
The current checkpoint is `113-wide-swdio.json`. Its native board,
`outputs/compact-m4/wide-routed/radio.kicad_pcb`, has eight GPIO
opens, zero native DRC violations and zero schematic parity issues.
Board SHA-256
`a185722df6f4a8b6dfeab6b2254afa046751f2911b4a06784d299a36a3255c7b`.

The editable native project, library caches, DRC report and routing
checkpoint are preserved in [m4-routing.zip](m4-routing.zip). Extract the
archive and open `radio.kicad_pro` in KiCad. This snapshot captures the
wider M4 work before the requested return to the 21.40 mm outline.
