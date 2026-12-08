# Read-only placement screening

For an actual placed `pcb-geometry/1` snapshot with approved class nominal
geometry, run:

```sh
python -m kicad_scene.routing.planning placed.json \\
  --output placement-screen.json --svg placement-screen.svg
```

The report records the exact input digest, every footprint envelope's area,
outline violations and envelope overlap flags, and candidate bundles of
two-terminal nets connecting the same physical parts. It compares physical
pad orders along the transverse axis, identifies reversals and permutations,
and reports the lower bound on a shared corridor's width using nominal
track widths and effective clearance. Missing nominal widths produce unknown
corridor estimates, not invented fabrication targets. Multi-row/tied
projections are explicitly ambiguous. The SVG shows the outline, component
envelopes, pads, keepouts and dashed bundle axes; the axes are not routed copper.

This is a pre-routing screening tool. The agent must still choose the
physical topology, establish authorized pin swaps and rotations, plan fanout,
via sites, layer transitions and obstacle-aware corridors, and obtain M3
approval. It does not establish side-aware courtyard legality or full
routability and does not automatically alter a schematic or placement.
Candidate bundles can contain electrically different nets: inspect their
requirements before submitting an atomic route group. Groups larger than
the supported 2–8-net atomic request need coordinated subgroups.
