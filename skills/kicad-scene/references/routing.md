# Bounded production routing

Use a pcb-geometry/1 board, an explicit pcb-route-board/1 or pcb-route-branch/1
intent, and effective manufacturing/project constraints. See the checkout's
docs/ROUTING.md for complete schemas, API and examples. Do not route raw
native board files by assuming an unsupported native-to-authoring conversion.

Example for a verified four-layer FR4 profile (select the actual profile):
```sh
kicad-scene manufacturer
kicad-scene constraints board.json --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed -o constraints.json
kicad-scene constraints board.json --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --check constraints.json
kicad-scene route board.json --intent routing-intent.json --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --fill -o routed.json --report route-report.json --format json
```

Read the small report before any board geometry. Specify allowed layers,
protected nets, terminal IDs, per-net widths, via budgets, search budgets and
plane intent. Resolve stale fingerprints by regenerating constraints and
intent against the actual current board, not deleting evidence. A route that
exhausts the search budget is blocked, not proven impossible.

Status: 0 accepted, 1 verification findings, 2 invalid configuration/capability,
3 partial/blocked/incomplete. Keep candidates separate. Inspect incomplete
artifacts only with explicit --allow-partial; never treat them as accepted.
Do not use --no-verify for engineering acceptance. Provisional plane geometry
is not a manufactured zone until filled and verified.

The native kernel is loaded or built on first use when possible; a slower
Python fallback is available. Discovery without --probe-routing does not build.
The router is bounded, not general-purpose, and does not implement
differential-pair routing, length tuning, impedance or field simulation.
Use the layout/optimizer specialists only for the relevant task.
