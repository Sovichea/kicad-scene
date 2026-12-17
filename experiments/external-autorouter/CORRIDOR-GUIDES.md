# Explicit fixed corridor guide preflight (experimental)

This tool does not replace the native route authoring, the Freerouting exporter,
or the matched echo importer. Draw or retain the reviewed straight copper
segments in the disposable **native seed first**, using their own actual net
identities. Prepare that exact native seed with the existing `route --prepare`
workflow. A rectangle or a desirable corridor without actual native copper is
not a conductor and cannot be listed. Do not add fictitious terminals or accept
a dangling guide that the autorouter bypassed.

Author a manifest using SHA-256 of the exact prepared JSON bytes and exact
intent bytes. IDs are the existing native track IDs in the prepared snapshot.
This hash binds reviewed input; it is not a manufacturing or approval signature.

```json
{
  "schema": "pcb-scoped-corridor-guides/1",
  "snapshot_sha256": "<prepared JSON SHA-256>",
  "intent_sha256": "<routing intent JSON SHA-256>",
  "layer": "F.Cu",
  "required_nets": ["/GPIO2", "/GPIO3"],
  "guide_track_ids": ["<existing track ID A>", "<existing track ID B>"],
  "minimum_clearance_mm": 0.15
}
```

Prepare the experimental exchange in a new directory:

```sh
PYTHONPATH=src python experiments/external-autorouter/corridor_guides.py \
  snapshot.json intent.json guides.json --output-dir guided-exchange
```

The hook is deliberately narrow: at least two scoped nets, one outer signal
layer, no new vias, every other net and layer protected. Every unprotected net
must be declared in the manifest and own an actual straight guide. The hook
checks the guide width, profile and effective clearance (the explicit floor
can only strengthen it), outline, hard keepouts, and explicitly reserved
stored power fill. It does not use ordinary derived zone fill as a clearance
witness, because open-path seeds can have stale or reflowed ground fill.
Baseline pad/via/clearance rules and stored project context still apply.
Any existing intentional constraints not represented by this projection
remain subject to native KiCad.

Use the emitted DSN unchanged for both control and target executions described
in [SCOPED-ECHO.md](SCOPED-ECHO.md). The hook delegates existing
`freerouting.export_design`: all input tracks are already protected by that
adapter, and the hook independently checks that each nominated guide appears
once as a noncollapsed `type protect` wire. It neither invents new copper nor
rewrites the router's session. Do not change the stage DSN after the recorded
hash. Keep exact input copper at merge; run the existing paired import with
`required_connected_nets` and separately prove selected guide copper belongs
to its intended terminal-connected path. A preflight success or a connected
pad pair alone cannot prove the router used the guide. A later staged edit
requires a new manifest and a separately bound snapshot.

This is a clearance and exchange witness, not clearance against every
conditional native rule, a flow/return study, router completion, or blind
automation. Always independently refill the merged native board, compare
protected power/plane fill, and run native DRC, connectivity and parity.

### Optional visual seam review

After merging an exchange, explicitly scope a read-only visual style scan to
the routed nets and layer:

```sh
PYTHONPATH=src python experiments/external-autorouter/corridor_seam_style.py \
  merged.kicad_pcb --layer F.Cu --net /GPIO2 --net /GPIO3
```

The scanner warns on a straight segment shorter than 0.25 mm with two
deflections greater than 20 degrees and same-direction flanking tracks
parallel to within 0.25 degrees. It identifies exact ends, lengths and IDs
in sorted order. The optional scan is not called by the exporter or importer,
does not create or edit copper, and its warnings do not change the exit code.
It reasons only about direct, same-net, same-layer straight segment endpoint
joins, not pad, via, arc or incidental same-net contact topology. It cannot
decide whether a particular step is necessary for clearance. On the exact
Easyduino guided prefill (`58fca69e…`), it reports two steps (GPIO2 0.165039 mm,
GPIO3 0.114268 mm); it does not report the GPIO2 collinear continuation.
