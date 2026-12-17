# Native route timing acceptance

Use this read-only putative-timing screen when the project requires preserving physical routing lengths. It is not a waveform, delay, impedance, return-path, or DRC verifier. The only supported metric is length of the actual serialized planar copper centerline in mm between the specified native pad centers. KiCad straight paths use their drawn endpoints and arcs are measured analytically. Vias may join declared-layer trace endpoints and are counted separately; the length of their barrels is **not evaluated**.

```json
{
  "schema": "pcb-route-timing-acceptance/1",
  "group": "memory control links",
  "measure": "planar_copper_centerline_mm",
  "basis": {"kind": "declared_requirement", "note": "Reviewed project route requirement ID"},
  "members": [
    {"net": "/exact/hierarchy/net",
     "from": {"ref": "U1", "pad": "A3"},
     "to": {"ref": "U2", "pad": "F7"},
     "min_mm": 18.0, "max_mm": 18.5}
  ]
}
```

The numbers above are example data, not defaults. Every row has explicit finite physical tolerances and exact, case-sensitive net and terminal identities. Use `basis.kind = "inferred_benchmark"` for a test-only bound recovered from an existing design; it cannot authorize product timing. An optional `"matching": {"max_span_mm": 0.20}` constrains the longest-minus-shortest of all members. No matching is inferred when it is omitted. Each member must also pass its own range even when a group match is present.

`kicad-scene route-timing-check candidate.kicad_pcb --intent requirements.json -o timing.json` exits 0 when all declared bounds pass, 1 on a rejected or unmeasurable path, and 2 on invalid intent/input. The digest-bound JSON documents the paths, limits, observed planar lengths, native route object identifiers, and explicitly unevaluated quantities. It never modifies the PCB or overwrites an evidence file.

The initial implementation intentionally only accepts an unambiguous two-terminal native centerline chain. Dangling, disconnected, duplicate, crossing, parallel, or branched centerlines and same-net area pours fail closed; stacked/coincident vias and offset-pad attachments are outside supported topology. Same-layer crossing checks use native centerlines, with conservative arc geometry tessellation for the intersection screen. The length is analytical, not a generated sketch, route estimate, or straight-line distance. Verify all independent physical checks and actual stackup when required.

For `escape-handoff`, embed the complete validated JSON above as the optional `timing_intent` member in the handoff input. It must cover every member net in the handoff. The guard runs on the **exact serialized candidate bytes before any output PCB can be written**. A result of `timing-rejected` may be reported but never emits the candidate. No supplied intent means timing remains `not_evaluated`; existing geometry-only behavior is not a physical signoff. A pre-existing coherent group checks its unchanged bytes when the gate is requested, and writes no output PCB.

When a candidate and a receipt are both requested, the gate runs before the atomic publication step. An on-spec receipt is linked before the board. If the receipt cannot be published, no board is published. A timing rejection only produces the requested diagnostic, without a top-level candidate artifact digest; its nested timing digest identifies the proposed bytes evaluated, not a file written to disk.
