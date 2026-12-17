# Experimental grouped BGA launch

The opt-in command proposes one atomic local launch bank. It does not
change the source board, narrow tracks or substitute via technology.
The source must retain its genuine native project and custom rules.
Conductive zones are not supported by this bounded generator.

```sh
kicad-scene escape-launch placed/board.kicad_pcb --spec launch.json
# Optional: stage a scratch directory with the exact project, rules and
# schematic tree, but no PCB yet. Keep the source board's basename.
kicad-scene escape-launch placed/board.kicad_pcb --spec launch.json \
  --candidate scratch/board.kicad_pcb -o launch-report.json
```

The default is a read-only JSON report. Return code 0 means the complete
bank was locally proposed, not that it passed native DRC; code 1 means no
tested local pattern fits (report only, never a candidate PCB); code 2 means
invalid, unsupported or unavailable input/output. The optional candidate and
report must not exist. Keep the input or candidate as the distinct parent of
later work, and run native verification on its exact bytes. The JSON receipt
binds the input board, rule files, and any emitted candidate by SHA-256.

Example `launch.json` for the Antmicro experiment below. These are the
declared dimensions for this case, not defaults or recommendations for
another board:

```json
{
  "schema": "pcb-escape-launch/1",
  "ref": "U2",
  "pads": ["A26", "A27", "A28"],
  "net_class": "Default",
  "outward": "west",
  "trace_width_mm": 0.082,
  "clearance_mm": 0.082,
  "via": {
    "type": "micro",
    "span": ["F.Cu", "In1.Cu"],
    "diameter_mm": 0.254,
    "drill_mm": 0.100
  }
}
```

Python callers can use `routing.escape_launch.propose(source, spec)` or
`routing.escape_launch.materialize_candidate(source, scratch_board, spec)`.

Input supplies no site coordinates. The tool derives pitch from 2–8 front
circular pads in a cardinal row, on distinct nets in the same declared
class. It tries four shared half-pitch offsets with a 45-degree top lead
and an adjacent-layer lead toward a handoff two pitches outward of the pad
row. Existing copper, layers, hard keepouts, board edges, drill spacing and
all interactions between proposed group members are screened. A group is
never emitted partly. Wrong technology/spans are errors; smaller via lands
or track widths are never silently substituted. Declared track, drill and
land dimensions must already be representable at native 1 nm precision.
Native serialization appends actual microvias and refuses overwrite or
changed project/rule bytes. This leaves the ordinary router’s full-stack-only writeback intact.

On the pinned [Antmicro OSM-L](https://github.com/antmicro/osm-l-bmc-som/tree/241e7d299ee2facb4149a8df5f21f0102b09e6a9)
(Apache-2.0), it chose three westward launches and 0.75 mm In1 leads at
the intended 0.082 mm width and F.Cu→In1 microvia geometry. Independent
native KiCad confirmed each chain and found only the 3 intentionally
unfinished handoff tails; inherited findings and parity were identical.
The full-board PCBNEW open count remained 1,627. Replacing the declared
via diameter with 0.400 mm in a deliberate negative rejected all four
patterns and produced zero members. Set
`KICAD_SCENE_ANTMICRO_ESCAPE_BOARD` to replay the actual fixture in
`tests/test_escape_launch.py`.

A proposal is not verification. Run `kicad-cli pcb drc --refill-zones
--schematic-parity --severity-all --format json` on exact parent and candidate
scratch copies, compare findings, and review native connectivity from pad to
handoff for every member. Finish destination routes before any broader
acceptance. Signal return, full constraints, further network
routing and fabrication require additional verification.
