# End-of-route alternating jog review

After the routed board has passed native connectivity/parity, examine
ordinary signal routes for avoidable small alternating turns. A short
step alone proves nothing: it may be an escape, tuning cell, or necessary
obstacle negotiation. Keep the input and any blind scored output immutable.
Review and distinguish any protected/paired/RF/tuned/power nets first;
never list them as ordinary signals in this tool.

From repository root with KiCad Scene installed, use actual reviewed net
names and resolved clearance minima for your board. The geometry-only report
requires explicit layer and net scope. A positive witness preserves endpoints,
width and path length, and passes the local copper check; it is not native DRC.
A screened window with no witness is not permission to hand-route it or a
proof that no alternative is possible. A bounded search may simply not find one.

    TOOL=experiments/external-autorouter
    python "$TOOL/alternating_jog_audit.py" "$BASELINE_PCB" \
      --layer "$LAYER" --net "$ORDINARY_NET" --minimum "$CLEARANCE_MM" \
      --edge-clearance "$EDGE_CLEARANCE_MM" > style-review.json

To apply the first witness only, copy the entire KiCad project to a new work
directory. Keep the PCB filename unchanged for schematic parity; remove only
that backup copy of the board before passing its path to `--first-candidate`.
The tool refuses overwrites and does not alter the source. Repeat after a
successful gate only, regenerating the witness against the new input.
Pass `--refill-net` only if the layer actually has that explicitly allowed
zone and its local refill is intended. Do not permit unreviewed plane changes.

Run pinned native KiCad with identical settings on both project copies. Keep
the audit input as the exact native-filled baseline, and use
`kicad-cli pcb drc --refill-zones --save-board --schematic-parity --format json`
on separate check copies. Preserve both reports. Gate the final copied board:

    python "$TOOL/route_style_gate.py" "$BASELINE_PCB" "$CANDIDATE_PCB" \
      "$BASELINE_DRC_JSON" "$CANDIDATE_DRC_JSON" "$WITNESS_JSON" > style-gate.json

By default the gate demands exact preservation of filled zone copper, exact
same native findings and no opens/parity differences; inherited findings
remain blockers outside this routing experiment. It verifies that only the
declared route segments changed and all fixed native objects stayed intact.
If a reviewed fill is allowed to change, declare one layer/net with
`--allow-fill-change LAYER NET` and separately review the fill delta and
return corridor. Do not claim SI, PDN, EMI or release signoff from this gate.

Easyduino replay retained the separate right-side RUN stitch and the
GPIO25 via negotiation because no safe substitution was witnessed for
either under this scope. Only one ordinary RUN four-segment window simplified
to two tracks. No example coordinates are required to find it.
