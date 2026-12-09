# Reference evidence probe (experimental)

Optional local `kicad-scene-reference` dependency, including the companion series endpoint validation patch. No production dependency or change to the routing engine. No network use. No catalog copying or new catalog infrastructure.

Example using the supplied Experiment C archive and the supplied catalog:

```sh
python experiments/external-autorouter/reference_catalog/catalog_probe.py \
  /path/to/catalog /path/to/experiment-c/evidence/placement/C-seed-geometry.json \
  /path/to/experiment-c/evidence/placement/placed-poses.json \
  --board antmicro-stm32h7-renode-reference-platform \
  --pattern antmicro-stm32h7-renode-reference-platform:bga_backside_decoupling:u1-3v3-gnd \
  --anchor U1 --net '+3V3=+3V3' --net GND=GND \
  --package-id 23b543153342a1899daababeb8791ca9e383296ad88991ecef4c2d99986260fd \
  --output probe.json
```

Run targeted regression with `REFERENCE_CATALOG=/path/to/catalog EXPERIMENT_C=/path/to/experiment-c python -m pytest -q experiments/external-autorouter/reference_catalog/test_catalog_probe.py`.

## Ownership boundary

The agent chooses reference, pattern, target role mapping and explicit net map. The existing catalog reader verifies compressed shards. Semantic checks verify the source endpoints, target physical pin IDs/positions, selected power nets and source return-via associations. The output is evidence to inspect, not a placement edit. Target capacitor selection and mapping, actual package dimensions, legal pose candidates, board constraints, and return-path decisions belong to the agent. Existing deterministic candidate placement and protected/external routing remain the execution path; independent target native verification is mandatory. The current prototype does not run a placement search or router, nor implement series-pattern target mapping. Do not infer whole-board compatibility from a matched anchor.

## Promotion gates

1. Regenerate the public reference package from licensed original sources with fixed series extraction, validate each board, check all source endpoint associations; pin new package ID.
2. Define and test explicit target component, pin and net maps; add negative tests for rotations, mirroring, package mismatch, duplicate pins and ambiguous roles.
3. Run bounded candidate search using actual target courtyard/escape geometry; compare against prior A/B/C with identical constraints and protected nets.
4. Run existing external router and independent connectivity/DRC/parity checks on selected candidate; measure signal path and return-path proxies by functional group, not a whole-board scalar cost.
5. Keep standalone baseline and existing workflows unchanged; optional dependency remains opt-in. No automatic reference-based decisions.
