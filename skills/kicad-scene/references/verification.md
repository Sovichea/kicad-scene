# Verification and constraint evidence

Separate electrical intent, physical connectivity, visual lint, manufacturing
constraints and optional native interoperability. Each has its own evidence.

```sh
kicad-scene erc project.kicad_sch --strict
kicad-scene netlist project.kicad_sch --strict -o netlist.json
kicad-scene parity project.kicad_sch --board board.json --strict
kicad-scene manufacturer
kicad-scene drc board.json --strict --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed
```
The profile above is an example only. Select the actual material, layers,
weights, stackup and process. Import a local manufacturer dataset with
`manufacturer --dataset PATH --coverage --coverage-only --format json`.
Use the same dataset/profile/stackup arguments for constraints, routing, fill,
export and DRC. Structural import does not establish complete rule coverage.

Inspect findings, status, unsupported coverage and exclusions. In strict
standalone ERC/DRC/parity, 0 means clean supported checks, 1 findings, 2
execution/configuration, 3 incomplete. Other commands have their own contracts;
check help. Unknown geometry, missing constraints and unresolved near-threshold
measurements are not evidence of compliance. Do not weaken mandatory floors or
drop incomplete findings. Resolve or clearly document them.

Use current-zone evidence for final copper checks; see [delivery](delivery.md).
Native KiCad verification is an independent optional gate:
`kicad-scene verify project.kicad_pro --native --parity`.
Record native status separately; unavailable/not run is not passed. Visual
lint, native advisories and engineering functional/SI/PI/EMC/thermal checks
are not interchangeable with standalone DRC.
